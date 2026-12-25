/* Small fixes for Creo under Wine, loaded through LD_PRELOAD.
 *
 * 1. Ports: Creo starts its own RPC port mapper (nmsd) on port 111 and binds client sockets to
 * ports below 1024. On Linux only root may do that, so Creo waits for timeouts for up to a minute.
 * Inside the Wine environment, this library moves such ports up by 50000 (111 -> 50111).
 * The system itself stays unchanged. If another program on this computer already listens on such a
 * port (CUPS on 631, VMware on 902), it counts as taken, and Creo picks the next one like on Windows.
 * Otherwise Creo would connect to that program and then not find itself.
 *
 * 2. Browser: the graphics process of Creo's browser (zbcefr.exe) draws into a window of another
 * process and never waits for window messages. Wine then does not send its drawing commands and the
 * page stays white or black. Here they are sent after every frame.
 *
 * 3. 3D view: two problems between Creo (xtop.exe) and the NVIDIA driver.
 * a) After switching documents, Creo shows two frames in quick succession, the second one gets lost
 *    and the view stays blank. Here every frame is finished before going on.
 * b) Creo smooths edges in its own buffer (FBO) but still asks for a window with built-in
 *    multisampling. In some sessions the driver then fails to present it ("Xid 69" in the kernel
 *    log), and after about 50 errors Creo hangs. Here Creo is only offered windows without
 *    multisampling. The picture stays smooth anyway.
 *
 * Build: cc -shared -fPIC -O2 -o creo-ports.so creo-ports.c -ldl
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <stdio.h>
#include <arpa/inet.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define SHIFT 50000
#define REAL(ret, name, ...) \
    static ret (*real)(__VA_ARGS__); \
    if (!real) real = (ret (*)(__VA_ARGS__))real_dlsym()(RTLD_NEXT, #name)

/* dlsym itself is replaced below, so get the original from glibc here */
typedef void *(*dlsym_t)(void *, const char *);
static dlsym_t real_dlsym(void)
{
    static dlsym_t f;
    if (!f) f = (dlsym_t)dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.34");
    if (!f) f = (dlsym_t)dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    return f;
}

static const struct sockaddr *shift(const struct sockaddr *a, socklen_t len,
                                    struct sockaddr_storage *buf, int only_pmap)
{
    if (!a || len < sizeof(struct sockaddr_in) || len > sizeof(*buf)) return a;
    if (a->sa_family != AF_INET && a->sa_family != AF_INET6) return a;
    /* sin_port and sin6_port are at the same offset */
    unsigned p = ntohs(((const struct sockaddr_in *)a)->sin_port);
    if (p == 0 || p >= 1024 || (only_pmap && p != 111)) return a;
    memcpy(buf, a, len);
    ((struct sockaddr_in *)buf)->sin_port = htons(p + SHIFT);
    return (struct sockaddr *)buf;
}

/* Does a program outside of the Wine environment listen on this port? */
static int is_taken(unsigned port)
{
    static const char *const tables[] = {"/proc/net/tcp", "/proc/net/tcp6"};
    char line[512];
    for (int i = 0; i < 2; i++) {
        FILE *f = fopen(tables[i], "re");
        if (!f) continue;
        unsigned p, state;
        while (fgets(line, sizeof(line), f))
            if (sscanf(line, " %*d: %*[0-9A-Fa-f]:%x %*[0-9A-Fa-f]:%*x %x", &p, &state) == 2 && p == port && state == 0x0A) {
                fclose(f);
                return 1;
            }
        fclose(f);
    }
    return 0;
}

int bind(int fd, const struct sockaddr *a, socklen_t len)
{
    REAL(int, bind, int, const struct sockaddr *, socklen_t);
    struct sockaddr_storage b;
    if (a && len >= sizeof(struct sockaddr_in) && (a->sa_family == AF_INET || a->sa_family == AF_INET6)) {
        unsigned p = ntohs(((const struct sockaddr_in *)a)->sin_port);
        if (p > 0 && p < 1024 && p != 111 && is_taken(p)) {
            errno = EADDRINUSE;
            return -1;
        }
    }
    /* CREO_LOCAL_PORT: offer this port (Creoson) on this computer only */
    const char *lp = getenv("CREO_LOCAL_PORT");
    if (lp && a && len >= sizeof(struct sockaddr_in) && len <= sizeof(b) &&
        (a->sa_family == AF_INET || a->sa_family == AF_INET6) &&
        ntohs(((const struct sockaddr_in *)a)->sin_port) == atoi(lp)) {
        memcpy(&b, a, len);
        if (a->sa_family == AF_INET)
            ((struct sockaddr_in *)&b)->sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        else
            inet_pton(AF_INET6, "::ffff:127.0.0.1", &((struct sockaddr_in6 *)&b)->sin6_addr);
        return real(fd, (struct sockaddr *)&b, len);
    }
    return real(fd, shift(a, len, &b, 0), len);
}

int connect(int fd, const struct sockaddr *a, socklen_t len)
{
    REAL(int, connect, int, const struct sockaddr *, socklen_t);
    struct sockaddr_storage b;
    return real(fd, shift(a, len, &b, 1), len);
}

ssize_t sendto(int fd, const void *d, size_t n, int fl, const struct sockaddr *a, socklen_t len)
{
    REAL(ssize_t, sendto, int, const void *, size_t, int, const struct sockaddr *, socklen_t);
    struct sockaddr_storage b;
    return real(fd, d, n, fl, shift(a, len, &b, 1), len);
}

ssize_t sendmsg(int fd, const struct msghdr *m, int fl)
{
    REAL(ssize_t, sendmsg, int, const struct msghdr *, int);
    struct sockaddr_storage b;
    struct msghdr c = *m;
    c.msg_name = (void *)shift(m->msg_name, m->msg_namelen, &b, 1);
    return real(fd, &c, fl);
}

/* ---- Browser: send drawing commands right away ---- */

static int is_program(const char *name)
{
    char b[512] = "";
    int fd = open("/proc/self/cmdline", O_RDONLY);
    if (fd >= 0) {
        ssize_t n = read(fd, b, sizeof(b) - 1);
        close(fd);
        for (ssize_t i = 0; i < n; i++) if (!b[i]) b[i] = ' ';
    }
    return strstr(b, name) != NULL;
}

static int is_browser(void)
{
    static int result = -1;
    if (result < 0) result = is_program("zbcefr.exe");
    return result;
}

/* libX11 is loaded later by Wine, so RTLD_NEXT does not find it */
static void *xfunc(const char *lib, const char *name)
{
    void *h = dlopen(lib, RTLD_LAZY | RTLD_NOLOAD);
    return h ? real_dlsym()(h, name) : NULL;
}

static void flush_browser(void *dpy)
{
    static int (*flush)(void *);
    if (!is_browser()) return;
    if (!flush) flush = (int (*)(void *))xfunc("libX11.so.6", "XFlush");
    if (flush) flush(dpy);
}

/* Wine puts every frame into a pixmap first, copies it to the window with XRender and then frees the
 * pixmap. Right after this last step is the right moment. */
int XFreePixmap(void *dpy, unsigned long pixmap)
{
    static int (*real)(void *, unsigned long);
    if (!real) *(void **)&real = xfunc("libX11.so.6", "XFreePixmap");
    int r = real ? real(dpy, pixmap) : 0;
    flush_browser(dpy);
    return r;
}

/* Path without XRender: copied straight into the window */
int XCopyArea(void *dpy, unsigned long s, unsigned long d, void *gc, int sx, int sy,
              unsigned w, unsigned h, int x, int y)
{
    static int (*real)(void *, unsigned long, unsigned long, void *, int, int, unsigned, unsigned, int, int);
    if (!real) *(void **)&real = xfunc("libX11.so.6", "XCopyArea");
    int r = real ? real(dpy, s, d, gc, sx, sy, w, h, x, y) : 0;
    flush_browser(dpy);
    return r;
}

/* ---- 3D view ---- */

static void *(*gl_address)(const char *);
static void **(*gl_configs)(void *, int, int *);
static void (*gl_swap)(void *, unsigned long);

/* 3a: wait after every frame until it is finished */
static void swap_buffers(void *dpy, unsigned long window)
{
    static void (*finish)(void);
    if (!finish) *(void **)&finish = gl_address("glFinish");
    gl_swap(dpy, window);
    if (finish) finish();
}

/* 3b: do not offer windows with built-in multisampling */
static void **fb_configs(void *dpy, int screen, int *count)
{
    enum { VENDOR = 1, SAMPLE_BUFFERS = 100000 }; /* GLX_VENDOR, GLX_SAMPLE_BUFFERS */
    const char *(*text)(void *, int);
    int (*attrib)(void *, void *, int, int *);
    *(void **)&text = gl_address("glXGetClientString");
    *(void **)&attrib = gl_address("glXGetFBConfigAttrib");

    void **f = gl_configs(dpy, screen, count);
    const char *h = text ? text(dpy, VENDOR) : NULL;
    if (!f || !attrib || !h || !strstr(h, "NVIDIA")) return f;
    int n = 0;
    for (int i = 0; i < *count; i++) {
        int v = 0;
        attrib(dpy, f[i], SAMPLE_BUFFERS, &v);
        if (!v) f[n++] = f[i];
    }
    *count = n;
    return f;
}

static void *get_address(const char *name)
{
    void *f = gl_address(name);
    if (f && !strcmp(name, "glXSwapBuffers")) {
        *(void **)&gl_swap = f;
        return swap_buffers;
    }
    if (f && !strcmp(name, "glXGetFBConfigs")) {
        *(void **)&gl_configs = f;
        return fb_configs;
    }
    return f;
}

/* Wine gets all OpenGL functions through glXGetProcAddressARB, and that function through dlsym.
 * All other requests are passed on unchanged (as a tail call, so that RTLD_NEXT stays correct). */
void *dlsym(void *restrict lib, const char *restrict name)
{
    static int creo = -1;
    if (!strcmp(name, "glXGetProcAddressARB")) {
        if (creo < 0) creo = is_program("xtop.exe");
        if (creo) {
            *(void **)&gl_address = real_dlsym()(lib, name);
            return gl_address ? get_address : NULL;
        }
    }
    return real_dlsym()(lib, name);
}
