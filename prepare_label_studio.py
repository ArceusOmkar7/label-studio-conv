"""
SAM2 → Label Studio Preparation Script
Usage: python prepare_label_studio.py --images path/to/images --coco path/to/merged_coco.json
"""

import argparse
import json
import os
import subprocess
import sys
import threading
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path


# ── CORS-enabled image server ────────────────────────────────────────────────

class CORSHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def log_message(self, format, *args):
        pass  # suppress request logs


def start_image_server(directory, port=8081):
    os.chdir(directory)
    server = HTTPServer(('localhost', port), CORSHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"[✓] Image server running at http://localhost:{port}")
    return server


# ── Converter ────────────────────────────────────────────────────────────────

def install_converter():
    subprocess.check_call(
        [sys.executable, '-m', 'pip', 'install', 'label-studio-converter', '-q']
    )


def convert_coco(coco_path, output_path, image_root_url):
    print(f"[→] Converting {coco_path} ...")
    result = subprocess.run([
        'label-studio-converter', 'import', 'coco',
        '-i', str(coco_path),
        '-o', str(output_path),
        '--image-root-url', image_root_url
    ], capture_output=True, text=True)

    if result.returncode != 0:
        print(result.stderr)
        raise RuntimeError("Converter failed")

    # Fix backslashes (Windows issue)
    with open(output_path) as f:
        content = f.read()
    content = content.replace('\\', '/')
    with open(output_path, 'w') as f:
        f.write(content)

    print(f"[✓] Label Studio tasks saved to {output_path}")


# ── Validate inputs ───────────────────────────────────────────────────────────

def validate(images_dir, coco_path):
    if not Path(images_dir).exists():
        raise FileNotFoundError(f"Images directory not found: {images_dir}")
    if not Path(coco_path).exists():
        raise FileNotFoundError(f"COCO JSON not found: {coco_path}")

    with open(coco_path) as f:
        coco = json.load(f)

    n_images = len(coco.get('images', []))
    n_anns = len(coco.get('annotations', []))
    images_in_dir = list(Path(images_dir).glob('*.jpg')) + list(Path(images_dir).glob('*.png'))

    print(f"[✓] Found {n_images} images and {n_anns} annotations in COCO JSON")
    print(f"[✓] Found {len(images_in_dir)} image files in {images_dir}")

    coco_filenames = {img['file_name'] for img in coco['images']}
    dir_filenames = {f.name for f in images_in_dir}
    missing = coco_filenames - dir_filenames
    if missing:
        print(f"[!] Warning: {len(missing)} images in COCO JSON not found in directory:")
        for m in missing:
            print(f"    - {m}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description='Convert SAM2 COCO annotations to Label Studio format')
    parser.add_argument('--images', required=True, help='Path to images directory')
    parser.add_argument('--coco', required=True, help='Path to merged_coco.json')
    parser.add_argument('--output', default='ls_tasks.json', help='Output Label Studio JSON path (default: ls_tasks.json)')
    parser.add_argument('--port', type=int, default=8081, help='Image server port (default: 8081)')
    parser.add_argument('--no-server', action='store_true', help='Skip starting image server (if already running)')
    args = parser.parse_args()

    images_dir = Path(args.images).resolve()
    coco_path = Path(args.coco).resolve()
    output_path = Path(args.output).resolve()
    port = args.port

    print("\n=== SAM2 → Label Studio Preparation ===\n")

    # Validate
    validate(images_dir, coco_path)

    # Install converter if needed
    try:
        import label_studio_converter
    except ImportError:
        print("[→] Installing label-studio-converter...")
        install_converter()

    # Image server
    images_parent = images_dir.parent
    images_folder = images_dir.name
    image_root_url = f"http://localhost:{port}/{images_folder}"

    if not args.no_server:
        server = start_image_server(str(images_parent), port)

    # Convert
    convert_coco(coco_path, output_path, image_root_url)

    # Done
    print(f"""
=== Done! ===

Next steps:
  1. Start Label Studio:         label-studio start
  2. Create a new project
  3. Use labeling config from:   {output_path.parent / (output_path.stem + '.label_config.xml')}
  4. Import tasks from:          {output_path}

{'  5. Image server is running — keep this terminal open!' if not args.no_server else '  5. Remember to serve images separately.'}
""")

    if not args.no_server:
        print("Press Ctrl+C to stop the image server.\n")
        try:
            threading.Event().wait()  # keep alive
        except KeyboardInterrupt:
            print("\n[✓] Image server stopped.")


if __name__ == '__main__':
    main()