# Checked functions

Result of `creo-check` with the English interface of Creo 13.4.0.0 University Edition, Wine 10.0, Ubuntu 26.04 and NVIDIA graphics:
**231 of 238 checks of the interface** and **150 of 150 Creoson checks** are ok.

None failed. Of the other seven, three commands are not offered by Creo with the test parts and this license (Simulate, Ansys Simulation,
Quilt/Body Form), Mold Layout, Mold Analysis and Flow Analysis need a license of their own, and with Parameters Creo sometimes
recommends newer material parameters in a speech bubble, the window opens anyway. The test parts were built by Creo on the test computer
right before. The whole check needed up to 12 GB of memory, including the desktop of the test environment.

For the interface, “ok” means: Creo accepts the command, the tool opens and can be closed again. Whether a result is correct in
engineering terms is not checked. The functions that were really used to build something are listed in the
[README](../README.md#what-works).

## The same task in the interface and in Creoson

| Task | Interface | Creoson |
| --- | --- | --- |
| Open, save, rename, backup | ok | `file.open`, `save`, `rename`, `backup` |
| Read and change dimensions | ok | `dimension.list`, `set`, then `file.regenerate` |
| Parameters, relations | ok | `parameter.*`, `file.relations_get`, `relations_set` |
| Material, mass | ok | `file.*material*`, `file.massprops` |
| Family table | ok | `familytable.*` |
| Suppress and rename features | ok | `feature.*` |
| New geometry (extrude, hole, round …) | ok | only through `interface.mapkey` or a STEP import |
| Sketch | ok | only through `interface.mapkey` |
| Assemble a part, bill of materials | ok | `file.assemble`, `bom.get_paths` |
| Drawing with views | ok | `drawing.*` |
| Export STEP, IGES, PDF, picture | ok | `interface.export_*` |
| Rendering, sheet metal, modules | ok | only through `interface.mapkey` |

## Interface

### Part

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| Extrude | Model > Shapes | `ProCmdFtExtrude` | ok |
| Revolve | Model > Shapes | `ProCmdFtRevolve` | ok |
| Sweep | Model > Shapes | `ProCmdFtLoft` | ok |
| Swept Blend | Model > Shapes | `ProCmdFtSweptBlend` | ok |
| Blend | Model > Shapes | `ProCmdFtPBlend` | ok |
| Rotational Blend | Model > Shapes | `ProCmdFtRBlend` | ok |
| Helical Sweep | Model > Shapes > Sweep | `ProCmdFtHelicalSweep` | ok |
| Volume Helical Sweep | Model > Shapes > Sweep | `ProCmdFt3dHlcSweep` | ok |
| Hole | Model > Engineering | `ProCmdHole` | ok |
| Round | Model > Engineering | `ProCmdRound` | ok |
| Edge Chamfer | Model > Engineering | `ProCmdChamferEdge` | ok |
| Draft | Model > Engineering | `ProCmdDraft` | ok |
| Shell | Model > Engineering | `ProCmdShell` | ok |
| Profile Rib | Model > Engineering > Rib | `ProCmdProfRib` | ok |
| Trajectory Rib | Model > Engineering > Rib | `ProCmdPlrib` | ok |
| Cosmetic Thread | Model > Engineering | `ProCmdCosmeticThread` | ok |
| Cosmetic Sketch | Model > Engineering | `ProCmdCosmeticSketch` | ok |
| Cosmetic Groove | Model > Engineering | `ProCmdCosmeticGroove` | ok |
| Toroidal Bend | Model > Engineering | `ProCmdToroidalBend` | ok |
| Spinal Bend | Model > Engineering | `ProCmdSpinalBend` | ok |
| Lattice | Model > Engineering | `ProCmdLattice` | ok |
| Plane | Model > Datum | `ProCmdDatumPlane` | ok |
| Axis | Model > Datum | `ProCmdDatumAxis` | ok |
| Point | Model > Datum | `ProCmdDatumPointGeneral` | ok |
| Offset Coordinate System | Model > Datum > Point | `ProCmdDatumPointOffsetCSys` | ok |
| Coordinate System | Model > Datum | `ProCmdDatumCsys` | ok |
| Curve through Points | Model > Datum > Curve | `ProCmdFtCrvTp` | ok |
| Curve from Equation | Model > Datum > Curve | `ProCmdFtCrvEqn` | ok |
| Graph | Model > Datum | `ProCmdDatumGraph` | ok |
| Reference | Model > Datum | `ProCmdDatumRefer` | ok |
| Pattern | Model > Editing | `ProCmdPattern` | ok |
| Mirror | Model > Editing | `ProCmdFtMirror` | ok |
| Project | Model > Editing | `ProCmdFtProject` | ok |
| Wrap | Model > Editing | `ProCmdFtWrap` | ok |
| Offset | Model > Editing | `ProCmdFtOffset` | ok |
| Remove | Model > Editing | `ProCmdFtRemoveSrf` | ok |
| Fill | Model > Surfaces | `ProCmdFtFill` | ok |
| Boundary Blend | Model > Surfaces | `ProCmdFtBndBlend` | ok |
| Style | Model > Surfaces | `ProCmdFreestyle` | ok |
| Freestyle | Model > Surfaces | `ProCmdSubdivision` | ok |
| Boolean Operations | Model > Body | `ProCmdBooleanbodies` | ok |
| Split/Trim Body | Model > Body | `ProCmdBodySplit` | ok |
| Regenerate | Model > Operations | `ProCmdRegenGrp` | ok |
| Reorder | Model > Operations | `ProCmdFeatReorder` | ok |
| Measure: Distance | Analysis > Measure | `ProCmdNaMeasureDistance` | ok |
| Measure: Length | Analysis > Measure | `ProCmdNaMeasureLength` | ok |
| Measure: Angle | Analysis > Measure | `ProCmdNaMeasureAngle` | ok |
| Measure: Diameter | Analysis > Measure | `ProCmdNaMeasureDiameter` | ok |
| Measure: Area | Analysis > Measure | `ProCmdNaMeasureArea` | ok |
| Measure: Volume | Analysis > Measure | `ProCmdNaMeasureVolume` | ok |
| Mass Properties | Analysis > Model Report | `ProCmdNaModelProperties` | ok |
| Short Edge | Analysis > Model Report | `ProCmdNaModelShortEdge` | ok |
| Thickness | Analysis > Inspect Geometry | `ProCmdNaGeometry3DThick` | ok |
| Draft Check | Analysis > Inspect Geometry | `ProCmdNaGeometryDraftCheck` | ok |
| Curvature | Analysis > Inspect Geometry | `ProCmdNaGeometryCurvature` | ok |
| Radius | Analysis > Inspect Geometry | `ProCmdNaGeometryRadius` | ok |
| Reflection | Analysis > Inspect Geometry | `ProCmdNaGeometryReflection` | ok |
| Offset Analysis | Analysis > Inspect Geometry | `ProCmdNaGeometryOffset` | ok |
| Deviation | Analysis > Inspect Geometry | `ProCmdNaGeometryDeviation` | ok |
| Sensitivity Analysis | Analysis > Design Study | `ProCmdDToolsSens` | ok |
| Feasibility/Optimization | Analysis > Design Study | `ProCmdDToolsOptim` | ok |
| Statistical Design Study | Analysis > Design Study | `ProCmdDToolsStat` | ok |
| Section: Planar | View > Model Display | `ProCmdXsecPlanar` | ok |
| Zone | View > Model Display | `ProCmdXsecZone` | ok |
| Appearances Manager | Tools > Utilities | `ProCmdViewAppManager` | ok |
| Image Editor | Tools > Utilities | `ProCmdViewImageEditor` | ok |
| Hatch Designer | Tools > Utilities | `ProCmdHatchPatDsgn` | ok |
| Auxiliary Applications | Tools > Utilities | `ProCmdUtilAux` | ok |
| Manage Views | View > Model Display | `ProCmdViewVisTool` | ok |
| Reorient | View > Orientation | `ProCmdViewOrient` | ok |
| Perspective View | View > Model Display | `ProCmdViewPerspectiveOnOff` | ok |
| Standard Orientation | View > Orientation | `ProCmdViewDefault` | ok |
| Refit | View > Orientation | `ProCmdViewRefit` | ok |
| Wireframe | View > Display Style | `ProCmdEnvWireframe` | ok |
| Hidden Line | View > Display Style | `ProCmdEnvHidden` | ok |
| No Hidden | View > Display Style | `ProCmdEnvNoHidden` | ok |
| Shading With Reflections | View > Display Style | `ProCmdEnvShadedReflect` | ok |
| Shading | View > Display Style | `ProCmdEnvShaded` | ok |
| Shading With Edges | View > Display Style | `ProCmdEnvShadedEdges` | ok |
| Parameters | Tools > Model Intent | `ProCmdMmParams` | note |
| Relations | Tools > Model Intent | `ProCmdMmRels` | ok |
| Family Table | Tools > Model Intent | `ProCmdMmFamTab` | ok |
| Model Properties | File > Prepare | `ProCmdMmModelProperties` | ok |
| Program | Tools > Model Intent | `ProCmdMmProgram` | ok |
| Model Information | Tools > Investigate | `ProCmdInfoModel` | ok |
| Feature List | Tools > Investigate | `ProCmdInfoFeatlist` | ok |
| Reference Viewer | Tools > Investigate | `ProCmdInfoProGRV` | ok |
| Find | Tools > Investigate | `ProCmdMdlTreeSearch` | ok |
| Feature Information | Tools > Investigate | `ProCmdInfoFeature` | ok |
| Model Player | Tools > Investigate | `ProCmdInfoRegen` | ok |
| Message Log | Tools > Investigate | `ProCmdInfoMsgLog` | ok |
| Compare Part: By Geometry | Tools > Investigate | `ProCmdUtilCompareMdlGeom` | ok |
| Mapkeys | Tools > Utilities | `ProCmdUtilMacros` | ok |
| Options | File | `ProCmdUtilPref` | ok |
| Annotation Feature | Annotate | `ProCmdAnnotationFeat` | ok |
| Dimension | Annotate | `ProCmdInsMenuMgr3dDim` | ok |
| Note | Annotate | `ProCmdDtlInsFreeNote` | ok |
| Geometric Tolerance | Annotate | `ProCmdIns3dGtolSpecTol` | ok |
| Surface Finish | Annotate | `ProCmdInsMenuMgr3dSfin` | ok |
| Symbol | Annotate | `ProCmdIns3dSymCustom` | ok |
| Move using Dragger | Flexible Modeling | `ProCmdFlexMove` | ok |
| Flexible Pattern | Flexible Modeling | `ProCmdFlexPattern` | ok |
| Substitute | Flexible Modeling | `ProCmdFlexsubst` | ok |
| FlexNet Publisher License Administration Guide | File > Help | `ProCmdLocalFlex` | ok |
| Create Empty Body | Model > Body | `ProCmdCreateEmptyBody` | ok |

### File

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| New | File | `ProCmdModelNew` | ok |
| Open | File | `ProCmdModelOpen` | ok |
| Save a Copy | File > Save As | `ProCmdModelSaveAs` | ok |
| Save a Backup | File > Save As | `ProCmdModelBackup` | ok |
| Rename | File > Manage File | `ProCmdModelRename` | ok |
| Print | File | `ProCmdModelPrint` | ok |
| Creo Parametric Help | File > Help | `ProCmdHelpSystem` | ok |
| About Creo Parametric | File > Help | `ProCmdHelpAboutProE` | ok |
| Hardware Check | File > Help | `ProCmdHelpSysInfo` | ok |

### Sketch

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| References | Sketch > Setup | `ProCmdSketReferences` | ok |
| Line Chain | Sketch > Sketching | `ProCmdSketLine` | ok |
| Line Tangent | Sketch > Sketching > Line | `ProCmdSketLine2Tng` | ok |
| Corner Rectangle | Sketch > Sketching | `ProCmdSketRectangle` | ok |
| Slanted Rectangle | Sketch > Sketching > Rectangle | `ProCmdSketSlantRectangle` | ok |
| Center Rectangle | Sketch > Sketching > Rectangle | `ProCmdSketCenterRectangle` | ok |
| Parallelogram | Sketch > Sketching > Rectangle | `ProCmdSketParallelogram` | ok |
| Circle | Sketch > Sketching | `ProCmdSketCenterPoint` | ok |
| Circle: Concentric | Sketch > Sketching > Circle | `ProCmdSketCircCon` | ok |
| Circle: 3 Point | Sketch > Sketching > Circle | `ProCmdSketCir3Pnt` | ok |
| Arc: 3-Point / Tangent End | Sketch > Sketching | `ProCmdSket3Point` | ok |
| Arc: Center and Ends | Sketch > Sketching > Arc | `ProCmdSketCenterEnds` | ok |
| Arc: 3 Tangent | Sketch > Sketching > Arc | `ProCmdSketArc3Tng` | ok |
| Arc: Concentric | Sketch > Sketching > Arc | `ProCmdSketArcConc` | ok |
| Conic | Sketch > Sketching > Arc | `ProCmdSketConic` | ok |
| Ellipse | Sketch > Sketching | `ProCmdSketSlntEllipseCntr` | ok |
| Spline | Sketch > Sketching | `ProCmdSketSpline` | ok |
| Fillet | Sketch > Sketching | `ProCmdSketCirFilletWConstr` | ok |
| Chamfer | Sketch > Sketching | `ProCmdSketEqualChamfer` | ok |
| Text | Sketch > Sketching | `ProCmdSketText` | ok |
| Offset | Sketch > Sketching | `ProCmdSketOffset` | ok |
| Thicken | Sketch > Sketching | `ProCmdSketOffsThicken` | ok |
| Project | Sketch > Sketching | `ProCmdSketProject` | ok |
| Centerline | Sketch > Sketching | `ProCmdSketCenterline` | ok |
| Point | Sketch > Sketching | `ProCmdSketPoint` | ok |
| Coordinate System | Sketch > Sketching | `ProCmdSketCoordSys` | ok |
| Geometry Centerline | Sketch > Datum | `ProCmdSketGeomCenterline` | ok |
| Geometry Point | Sketch > Datum | `ProCmdSketGeomPoint` | ok |
| Construction Mode | Sketch > Sketching | `ProCmdSketConstructionMode` | ok |
| Palette | Sketch > Sketching | `ProCmdSketPalette` | ok |
| Delete Segment | Sketch > Editing | `ProCmdEditDelSeg` | ok |
| Corner | Sketch > Editing | `ProCmdEditCorner` | ok |
| Divide | Sketch > Editing | `ProCmdEditSplit` | ok |
| Vertical | Sketch > Constrain | `ProCmdSketVerticalConstr` | ok |
| Horizontal | Sketch > Constrain | `ProCmdSketHorizConstr` | ok |
| Perpendicular | Sketch > Constrain | `ProCmdSketOrthogConstr` | ok |
| Tangent | Sketch > Constrain | `ProCmdSketTangentConstr` | ok |
| Mid-point | Sketch > Constrain | `ProCmdSketMidPointConstr` | ok |
| Coincident | Sketch > Constrain | `ProCmdSketAlignConstr` | ok |
| Symmetric | Sketch > Constrain | `ProCmdSketSymmetryConstr` | ok |
| Equal | Sketch > Constrain | `ProCmdSketEqualConstr` | ok |
| Parallel | Sketch > Constrain | `ProCmdSketParallelConstr` | ok |
| Dimension | Sketch > Dimension | `ProCmdSketDimension` | ok |
| Perimeter | Sketch > Dimension | `ProCmdSketPerimeter` | ok |
| Baseline | Sketch > Dimension | `ProCmdSketBaseline` | ok |
| Reference | Sketch > Dimension | `ProCmdSketDimRef` | ok |
| Shade Closed Loops | Sketch > Inspect | `ProCmdSketShadeClosedLoops` | ok |
| Highlight Open Ends | Sketch > Inspect | `ProCmdSketHighOpenEnds` | ok |

### Applications

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| Appearances | View > Appearance | `ProCmdViewGallery` | ok |
| Render Studio | Applications > Rendering | `ProCmdPhotoRealRend` | ok |
| Mold Analysis | Applications > Simulation | `ProCmdCmaApp` | note |
| Simulate | Applications > Simulation | `ProCmdAppMechanica` | not available |
| Ansys Simulation | Applications > Simulation | `ProCmdSimAim` | not available |
| Generative Design | Applications > Engineering | `ProCmdSimGd` | ok |
| Flow Analysis | Applications > Simulation | `ProCmdUtilAppCFD` | note |
| Welding | Applications > Engineering | `ProCmdUtilAppPrtWeld` | ok |
| GD&T Advisor | Applications > GD&T | `ProCmdUtilAppPrtGDT` | ok |
| EZ Tolerance Analysis | Applications | `ProCmdUtilAppEztol` | ok |

### Assembly

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| Assemble | Model > Component | `ProCmdCompAssem` | ok |
| Create | Model > Component | `ProCmdCompCreate` | ok |
| Drag Components | Model > Component | `PMechCmdAsmDrag` | ok |
| Mirror Component | Model > Component | `ProCmdCompMirror` | ok |
| Extrude | Model > Cut & Surface | `ProCmdFtExtrude` | ok |
| Hole | Model > Cut & Surface | `ProCmdHole` | ok |
| Plane | Model > Datum | `ProCmdDatumPlane` | ok |
| Manage Views | Model > Model Display | `ProCmdViewVisTool` | ok |
| Exploded View | Model > Model Display | `ProCmdExplodeToggle` | ok |
| Edit Position | Model > Model Display | `ProCmdViewEditPosition` | ok |
| Appearances Manager | View | `ProCmdViewAppManager` | ok |
| Bill of Materials | Model > Investigate | `ProCmdInfoBom` | ok |
| Global Interference | Analysis > Inspect Geometry | `ProCmdNaModelGlobalInterfe` | ok |
| Global Clearance | Analysis > Inspect Geometry | `ProCmdNaModelGlobalClearan` | ok |
| Mass Properties | Analysis | `ProCmdNaModelProperties` | ok |
| Family Table | Tools | `ProCmdMmFamTab` | ok |
| Mechanism | Applications > Motion | `ProCmdUtilAppMech` | ok |
| Animation | Applications > Motion | `ProCmdUtilAppAnim` | ok |
| Welding | Applications > Engineering | `ProCmdUtilAppAsmWeld` | ok |
| Cabling | Applications > Engineering | `ProCmdUtilAppCable` | ok |
| Piping | Applications > Engineering | `ProCmdUtilAppPipe` | ok |
| Mold Layout | Applications > Engineering | `ProCmdUtilAppAsmMoldLayout` | no license |

### Sheetmetal

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| Planar | Sheetmetal > Walls | `ProCmdSmtWallFlatUnat` | ok |
| Extrude | Sheetmetal > Walls | `ProCmdFtExtrudeWall` | ok |
| Flat | Sheetmetal > Walls | `ProCmdSmtWallFlat` | ok |
| Flange | Sheetmetal > Walls | `ProCmdSmtWallFlange` | ok |
| Bend | Sheetmetal > Bends | `ProCmdSmtBend` | ok |
| Planar Bend | Sheetmetal > Bends | `ProCmdSmtPlanarBend` | ok |
| Unbend | Sheetmetal > Bends | `ProCmdSmtUnbend` | ok |
| Bend Back | Sheetmetal > Bends | `ProCmdSmtBendBack` | ok |
| Flat Pattern Manager | Sheetmetal > Bends | `ProCmdSmtFlatPatMgr` | ok |
| Edge Rip | Sheetmetal > Engineering | `ProCmdSmtRipEdge` | ok |
| Surface Rip | Sheetmetal > Engineering | `ProCmdSmtRipSrf` | ok |
| Rip Connect | Sheetmetal > Engineering | `ProCmdSmtRipConn` | ok |
| Corner Relief | Sheetmetal > Engineering | `ProCmdSmtCornRelief` | ok |
| Conversion | Sheetmetal > Engineering | `ProCmdSmtConversion` | ok |
| Die Form | Sheetmetal > Engineering | `ProCmdSmtForm` | ok |
| Quilt/Body Form | Sheetmetal > Engineering | `ProCmdSmtPunchQuilt` | not available |
| Sketched Form | Sheetmetal > Engineering | `ProCmdSmtSketchForm` | ok |
| Extend | Sheetmetal > Editing | `ProCmdSmtWallExtendNew` | ok |
| Join | Sheetmetal > Editing | `ProCmdSmtJoinWalls` | ok |
| Sheetmetal Preferences | File > Prepare | `ProCmdSmtPrefDlg` | ok |
| Hole | Model > Engineering | `ProCmdHole` | ok |

### Simulation

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| Live Simulation runs |  |  | ok |
| Stress colors on the part |  |  | ok |

### Drawing

| Function | Place | Command | Result |
| --- | --- | --- | --- |
| General View | Layout > Model Views | `ProCmdDwgViewGen` | ok |
| Projection View | Layout > Model Views | `ProCmdDwgViewProj` | ok |
| Detailed View | Layout > Model Views | `ProCmdDwgViewDet` | ok |
| Auxiliary View | Layout > Model Views | `ProCmdDwgViewAux` | ok |
| Revolved View | Layout > Model Views | `ProCmdDwgViewRev` | ok |
| New Sheet | Layout > Document | `ProCmdDwgShtAdd` | ok |
| Table | Table > Table | `ProCmdDwgTblInsert` | ok |
| Table from File | Table > Table | `ProCmdDwgTblFromFile` | ok |
| Repeat Region | Table > Data | `ProCmdDwgTblRepeatRegion` | ok |
| Show Model Annotations | Annotate | `ProCmdDwgShowAllAnnots` | ok |
| Dimension | Annotate | `ProCmdDwgCrStdNewRefDim` | ok |
| Note | Annotate | `ProCmdDtlInsFreeNote` | ok |
| Geometric Tolerance | Annotate | `ProCmdDwgCrGtolSpecTol` | ok |
| Surface Finish | Annotate | `ProCmdDwgCreateSurfFin` | ok |
| Symbol | Annotate | `ProCmdDwgCrSymInstCust` | ok |
| Balloon Note | Annotate | `ProCmdDwgCreateBallon` | ok |
| Create Snap Line | Annotate | `ProCmdDwgCrSnapLine` | ok |
| Settings | File | `ProCmdDwgPubSettings` | ok |
| Quick Export | File > Save As | `ProCmdQuickExport` | ok |
| Export | File > Save As | `ProCmdExportPreview` | ok |
| Line | Sketch | `ProCmdDwgCeLine` | ok |

## Creoson

| Function | Result |
| --- | --- |
| `creo.cd` | ok |
| `creo.pwd` | ok |
| `creo.mkdir` | ok |
| `creo.list_dirs` | ok |
| `creo.rmdir` | ok |
| `creo.list_files` | ok |
| `creo.get_config` | ok |
| `creo.set_config` | ok |
| `creo.get_std_color` | ok |
| `creo.set_std_color` | ok |
| `interface.import_file` | ok |
| `file.open` | ok |
| `file.get_active` | ok |
| `file.is_active` | ok |
| `file.exists` | ok |
| `file.get_fileinfo` | ok |
| `file.list` | ok |
| `file.display` | ok |
| `file.refresh` | ok |
| `file.repaint` | ok |
| `file.regenerate` | ok |
| `file.open_errors` | ok |
| `file.get_accuracy` | ok |
| `file.get_length_units` | ok |
| `file.get_mass_units` | ok |
| `file.get_unit_system` | ok |
| `file.list_simp_reps` | ok |
| `file.relations_set` | ok |
| `file.relations_get` | ok |
| `file.relations_set` | ok |
| `file.postregen_relations_set` | ok |
| `file.postregen_relations_get` | ok |
| `file.postregen_relations_set` | ok |
| `file.load_material_file` | ok |
| `file.set_cur_material` | ok |
| `file.get_cur_material` | ok |
| `file.list_materials` | ok |
| `file.get_cur_material_wildcard` | ok |
| `file.list_materials_wildcard` | ok |
| `file.massprops` | ok |
| `geometry.bound_box` | ok |
| `geometry.get_surfaces` | ok |
| `geometry.get_edges` | ok |
| `parameter.set` | ok |
| `parameter.exists` | ok |
| `parameter.list` | ok |
| `parameter.copy` | ok |
| `parameter.set_designated` | ok |
| `parameter.delete` | ok |
| `parameter.delete` | ok |
| `dimension.list` | ok |
| `dimension.list_detail` | ok |
| `dimension.set` | ok |
| `file.regenerate` | ok |
| `dimension.list` | ok |
| `dimension.set` | ok |
| `file.regenerate` | ok |
| `dimension.show` | ok |
| `dimension.show` | ok |
| `feature.list` | ok |
| `feature.rename` | ok |
| `feature.rename` | ok |
| `feature.set_param` | ok |
| `feature.param_exists` | ok |
| `feature.list_params` | ok |
| `feature.delete_param` | ok |
| `feature.list_selected` | ok |
| `layer.list` | ok |
| `layer.exists` | ok |
| `view.list` | ok |
| `view.activate` | ok |
| `view.save` | ok |
| `view.list_exploded` | ok |
| `note.set` | ok |
| `note.get` | ok |
| `note.exists` | ok |
| `note.list` | ok |
| `note.copy` | ok |
| `note.delete` | ok |
| `note.delete` | ok |
| `familytable.add_inst` | ok |
| `familytable.exists` | ok |
| `familytable.list` | ok |
| `file.has_instances` | ok |
| `file.list_instances` | ok |
| `familytable.get_header` | ok |
| `familytable.get_row` | ok |
| `familytable.list_tree` | ok |
| `familytable.get_parents` | ok |
| `familytable.delete_inst` | ok |
| `familytable.delete` | ok |
| `file.display` | ok |
| `interface.export_file` | ok |
| `interface.export_file` | ok |
| `interface.export_file` | ok |
| `interface.export_file` | ok |
| `interface.export_file` | ok |
| `interface.export_image` | ok |
| `interface.export_image` | ok |
| `interface.export_image` | ok |
| `interface.export_image` | ok |
| `interface.export_pdf` | ok |
| `interface.export_3dpdf` | ok |
| `interface.plot` | ok |
| `interface.export_program` | ok |
| `file.open` | ok |
| `file.assemble` | ok |
| `file.assemble` | ok |
| `bom.get_paths` | ok |
| `file.get_transform` | ok |
| `file.regenerate` | ok |
| `geometry.bound_box` | ok |
| `file.save` | ok |
| `drawing.create` | ok |
| `drawing.list_models` | ok |
| `drawing.get_cur_model` | ok |
| `drawing.add_model` | ok |
| `drawing.set_cur_model` | ok |
| `drawing.create_gen_view` | ok |
| `drawing.create_proj_view` | ok |
| `drawing.list_views` | ok |
| `drawing.list_view_details` | ok |
| `drawing.get_view_loc` | ok |
| `drawing.set_view_loc` | ok |
| `drawing.get_view_scale` | ok |
| `drawing.scale_view` | ok |
| `drawing.get_view_sheet` | ok |
| `drawing.view_bound_box` | ok |
| `drawing.rename_view` | ok |
| `drawing.add_sheet` | ok |
| `drawing.get_num_sheets` | ok |
| `drawing.select_sheet` | ok |
| `drawing.get_cur_sheet` | ok |
| `drawing.get_sheet_size` | ok |
| `drawing.get_sheet_scale` | ok |
| `drawing.scale_sheet` | ok |
| `drawing.get_sheet_format` | ok |
| `drawing.list_symbols` | ok |
| `drawing.regenerate_sheet` | ok |
| `drawing.regenerate` | ok |
| `drawing.delete_sheet` | ok |
| `interface.export_pdf` | ok |
| `interface.export_file` | ok |
| `drawing.delete_view` | ok |
| `file.save` | ok |
| `file.rename` | ok |
| `file.rename` | ok |
| `file.backup` | ok |
| `file.erase` | ok |
| `file.open` | ok |
