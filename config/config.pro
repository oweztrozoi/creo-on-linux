! Creo on Linux (Wine)
! No welcome window at startup
enable_resource_center no
! Millimeters instead of inches by default (mmNs: millimeter, newton, second)
pro_unit_length unit_mm
template_solidpart $PRO_DIRECTORY\templates\mmns_part_solid_abs.prt
template_designasm $PRO_DIRECTORY\templates\mmns_asm_design_abs.asm
template_sheetmetalpart $PRO_DIRECTORY\templates\mmns_part_sheetmetal_abs.prt
tolerance_standard iso
! Open exported PDFs with a Linux program instead of Acrobat Reader
acrobat_reader C:\windows\system32\winebrowser.exe
