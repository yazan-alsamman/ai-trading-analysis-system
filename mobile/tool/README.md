# tool/

- `launcher_icon/`: Android launcher + notification icons from the Welcome logo (`BrandGlyph`). Regenerate with `flutter test tool/launcher_icon/generate_icons_test.dart` (writes `android/app/src/main/res/{drawable,mipmap-*}` and previews in `build/icon_preview/`); edit the geometry or colours in `icon_geometry.dart` only.
