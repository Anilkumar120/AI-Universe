# Image upload compatibility – v0.9.1

## Accepted reference image types

PNG, JPG, JPEG, JPE, JFIF, WEBP, BMP, GIF (first frame), TIF, TIFF and ICO are decoded with Pillow and normalized to PNG before they are stored. This removes the previous mismatch where the browser chooser only advertised PNG/JPEG/WEBP and the API rejected common camera/export formats.

HEIC/HEIF and AVIF are accepted by the chooser but need optional decoders. Install `pillow-heif` for HEIC/HEIF or `pillow-avif-plugin` for AVIF in the same Python environment. If those decoders are unavailable, the API returns an explicit conversion hint instead of the generic “File type is not allowed” message. SVG is intentionally rejected; export SVG to PNG/JPG first.

The current frontend upload proxy limits a single reference upload to 3.8 MB to remain below typical serverless request body limits. Reduce/export large images before upload. The API also enforces `MAX_UPLOAD_MB` and a 50-megapixel decoded-image ceiling.

All accepted raster images are stored as UUID-named PNGs, so downstream image and video reference loaders receive `.png` and do not need per-format decoder support.

## Important rendering limitation

The CPU media engine is procedural artwork/2.5D effects. It does not infer arbitrary new photorealistic pictures or reconstruct a fully rigged 3D character from an uploaded image. The browser 3D preview builds preset low-poly Three.js geometry and can display an uploaded image as a reference texture; true prompt-generated cinematic 3D requires suitable 3D assets/models and materially stronger compute.
