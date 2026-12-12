from http.server import HTTPServer as HS, SimpleHTTPRequestHandler as SHRH
import os
import ssl
import base64
import html
import re
import zipfile
import urllib.parse
from subprocess import getoutput as run
import colorama

# Initialize colorama to fix ANSI escape codes on both Windows and Android
colorama.init(autoreset=True)

HOST = "0.0.0.0"
PORT = 443  # Standard secure HTTPS port
USERNAME = "admin"
PASSWORD = "password123"  # Change this to your preferred password!
HOME = os.path.join(os.getcwd(), "cert.pem")

def resource_path(relative_path):
    if hasattr(os.sys, "_MEIPASS"):
        return os.path.join(os.sys._MEIPASS, relative_path)
    return os.path.join(os.getcwd(), relative_path)

HOME = resource_path("cert.pem")

def check_or_create_certs():
    cert_file = HOME
    if not os.path.exists(cert_file):
        print("\x1b[93m[INFO] Creating secure encryption key (cert.pem)...\x1b[0m")
        try:
            run([
                "openssl", "req", "-x509", "-newkey", "rsa:2048",
                "-keyout", cert_file, "-out", cert_file,
                "-days", "365", "-nodes",
                "-subj", "/CN=localhost"
            ], capture_output=True)
        except Exception:
            print("\x1b[91m[ERROR] Could not automatically create encryption key. Please place a 'cert.pem' file in this folder.\x1b[0m")
    return cert_file

class SecureAuthHandler(SHRH):
    def do_AUTHHEAD(self):
        self.send_response(401)
        self.send_header('WWW-Authenticate', 'Basic realm="Protected Server"')
        self.send_header('Content-type', 'text/html')
        self.end_headers()

    def handle_auth(self):
        auth_header = self.headers.get('Authorization')
        if auth_header is None:
            self.do_AUTHHEAD()
            self.wfile.write(b'Authorization required.')
            return False

        if auth_header.startswith('Basic '):
            try:
                encoded_credentials = auth_header.split(' ')[1]
                decoded = base64.b64decode(encoded_credentials).decode('utf-8')
                username, password = decoded.split(':', 1)
                if username == USERNAME and password == PASSWORD:
                    return True
            except Exception:
                pass

        self.do_AUTHHEAD()
        self.wfile.write(b'Invalid Username or Password.')
        return False

    def do_GET(self):
        if not self.handle_auth():
            return

        # Parse query configurations if any exist
        parsed_url = urllib.parse.urlparse(self.path)
        query_params = urllib.parse.parse_qs(parsed_url.query)

        # 1. Handle ZIP Folder Request Option
        if 'download_zip' in query_params:
            dir_to_zip = self.translate_path(parsed_url.path)
            if os.path.isdir(dir_to_zip):
                folder_name = os.path.basename(os.path.normpath(dir_to_zip)) or "folder"
                self.send_response(200)
                self.send_header('Content-Type', 'application/zip')
                self.send_header('Content-Disposition', f'attachment; filename="{folder_name}.zip"')
                self.end_headers()

                with zipfile.ZipFile(self.wfile, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                    for root, dirs, files in os.walk(dir_to_zip):
                        for file in files:
                            file_path = os.path.join(root, file)
                            arcname = os.path.relpath(file_path, dir_to_zip)
                            zip_file.write(file_path, arcname)
                return
            else:
                self.send_error(444, "Target directory not found")
                return

        # 2. Handle Autoplay Theatre Presentation Mode
        if 'autoplay_gallery' in query_params:
            # FIX: Safely unpack the extension string from the query list parameter
            ext_list = query_params.get('ext', [''])
            ext_str = ext_list[0] if ext_list else ''
            self.render_autoplay_gallery(parsed_url.path, ext_str)
            return

        # 3. Handle Regular Video/Audio Range Seeking Actions
        physical_path = self.translate_path(parsed_url.path)
        if os.path.isfile(physical_path):
            range_header = self.headers.get('Range', None)
            if range_header and range_header.startswith('bytes='):
                self.handle_range_request(physical_path, range_header)
                return

        # Fallback to standard request routines
        super().do_GET()

    def handle_range_request(self, file_path, range_header):
        """Processes partial content segments to keep timelines functional."""
        try:
            file_size = os.path.getsize(file_path)
            range_match = re.match(r'bytes=(\d+)-(\d*)', range_header)

            start = int(range_match.group(1))
            end = range_match.group(2)
            end = int(end) if end else file_size - 1

            if start >= file_size:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{file_size}')
                self.end_headers()
                return

            chunk_length = (end - start) + 1

            self.send_response(206)
            self.send_header('Content-Type', self.guess_type(file_path))
            self.send_header('Content-Range', f'bytes {start}-{end}/{file_size}')
            self.send_header('Content-Length', str(chunk_length))
            self.send_header('Accept-Ranges', 'bytes')
            self.end_headers()

            with open(file_path, 'rb') as f:
                f.seek(start)
                remaining = chunk_length
                while remaining > 0:
                    buffer = f.read(min(remaining, 64 * 1024))
                    if not buffer:
                        break
                    self.wfile.write(buffer)
                    remaining -= len(buffer)
        except Exception:
            pass

    def do_POST(self):
        """Processes incoming file uploads sent via the HTML form."""
        if not self.handle_auth():
            return

        success, message = self.deal_post_data()

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

        status_color = "#28a745" if success else "#dc3545"
        response_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Upload Status</title>
    <style>
        body {{ font-family: 'Segoe UI', sans-serif; background-color: #f4f7f6; text-align: center; padding: 50px; }}
        .card {{ background: white; padding: 30px; border-radius: 8px; display: inline-block; box-shadow: 0 4px 15px rgba(0,0,0,0.05); max-width: 400px; }}
        h1 {{ color: {status_color}; }}
        a {{ display: inline-block; margin-top: 20px; padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 5px; }}
    </style>
</head>
<body>
    <div class="card">
        <h1>{"🎉 Success!" if success else "❌ Upload Failed"}</h1>
        <p>{html.escape(message)}</p>
        <a href="{html.escape(self.path)}">Back to Files</a>
    </div>
</body>
</html>
"""
        self.wfile.write(response_html.encode('utf-8'))

    def deal_post_data(self):
        """Parses the multipart/form-data payload to isolate and save the file safely."""
        try:
            content_type = self.headers.get('Content-Type')
            if not content_type:
                return False, "Missing Content-Type header."

            boundary = content_type.split("boundary=")[1].encode('utf-8')
            remain_bytes = int(self.headers.get('Content-Length', 0))

            line = self.rfile.readline()
            remain_bytes -= len(line)
            if boundary not in line:
                return False, "Data does not begin with form boundary."

            line = self.rfile.readline()
            remain_bytes -= len(line)

            fn_match = re.search(r'Content-Disposition.*name="file"; filename="(.*)"', line.decode('utf-8', errors='ignore'))
            if not fn_match:
                return False, "Unable to find valid file identity metadata."

            filename = fn_match.group(1)
            filename = os.path.basename(filename)
            if not filename:
                return False, "Empty or invalid file selection."

            while True:
                line = self.rfile.readline()
                remain_bytes -= len(line)
                if line.strip() == b'':
                    break

            target_dir = self.translate_path(self.path)
            out_file_path = os.path.join(target_dir, filename)

            with open(out_file_path, 'wb') as output_file:
                pre_line = self.rfile.readline()
                remain_bytes -= len(pre_line)
                while remain_bytes > 0:
                    line = self.rfile.readline()
                    remain_bytes -= len(line)
                    if boundary in line:
                        if pre_line.endswith(b'\r\n'):
                            pre_line = pre_line[:-2]
                        elif pre_line.endswith(b'\n'):
                            pre_line = pre_line[:-1]
                        output_file.write(pre_line)
                        return True, f"File '{filename}' successfully saved here."
                    else:
                        output_file.write(pre_line)
                        pre_line = line

            return False, "Connection terminated unexpectedly before upload completed."
        except Exception as e:
            return False, f"Server error occurred: {str(e)}"

    def list_directory(self, path):
        """Overrides directory lists with integrated ZIP utilities and autoplay buttons."""
        try:
            dir_list = os.listdir(path)
        except OSError:
            self.send_error(404, "No permission to list directory")
            return None

        dir_list.sort(key=lambda a: a.lower())

        enc = 'utf-8'
        displaypath = html.escape(self.path)

        # Scrape extension types inside this directory to discover multi-file sets
        media_groups = {}
        target_exts = {'.mp4', '.m4v', '.webm', '.ogg', '.mp3', '.wav'}

        for name in dir_list:
            fullname = os.path.join(path, name)
            if os.path.isfile(fullname):
                _, ext = os.path.splitext(name.lower())
                if ext in target_exts:
                    media_groups[ext] = media_groups.get(ext, 0) + 1

        html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="{enc}">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Welcome to Your Home Cloud</title>
    <style>
        body {{ font-family: 'Segoe UI', sans-serif; background-color: #f4f7f6; margin: 0; padding: 0; color: #333; }}
        .hero {{ background: linear-gradient(135deg, #007bff, #0056b3); color: white; padding: 40px 20px; text-align: center; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }}
        .hero h1 {{ margin: 0; font-size: 2.5rem; }}
        .hero p {{ margin: 10px 0 0 0; font-size: 1.1rem; opacity: 0.9; }}
        .container {{ max-width: 900px; margin: 30px auto; padding: 20px; background: white; border-radius: 8px; box-shadow: 0 4px 15px rgba(0,0,0,0.05); }}
        .path-banner {{ background-color: #e9ecef; padding: 10px 15px; border-radius: 5px; font-weight: bold; color: #495057; margin-bottom: 20px; word-break: break-all; }}
        .upload-section {{ background: #fdfdfd; border: 2px dashed #ccd; padding: 20px; border-radius: 6px; margin-bottom: 25px; text-align: center; }}
        .upload-btn {{ background: #28a745; color: white; border: none; padding: 10px 20px; border-radius: 4px; cursor: pointer; font-weight: bold; }}
        .autoplay-bar {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 20px; background: #e3f2fd; padding: 15px; border-radius: 6px; border: 1px solid #bbdefb; }}
        .autoplay-link {{ text-decoration: none; padding: 8px 15px; background: #1565c0; color: white; border-radius: 4px; font-size: 0.9rem; font-weight: bold; }}
        .file-list {{ list-style: none; padding: 0; margin: 0; }}
        .file-item {{ border-bottom: 1px solid #edf2f7; display: flex; justify-content: space-between; align-items: center; }}
        .file-link {{ display: flex; align-items: center; padding: 14px 18px; text-decoration: none; color: #007bff; font-size: 1.05rem; flex-grow: 1; }}
        .zip-btn {{ text-decoration: none; margin-right: 15px; padding: 6px 12px; background: #fd7e14; color: white; border-radius: 4px; font-size: 0.85rem; font-weight: bold; }}
        .zip-btn:hover {{ background: #e0630c; }}
        .icon {{ margin-right: 15px; font-size: 1.3rem; }}
        .up-dir {{ font-weight: bold; color: #28a745; }}
    </style>
</head>
<body>
    <div class="hero">
        <h1>👋 Welcome to Your Private Cloud Server</h1>
        <p>Your connection is completely encrypted and secure.</p>
    </div>
    <div class="container">
        <div class="path-banner">📂 Current Location: {displaypath}</div>

        {'''<div class="autoplay-bar">
            <span style="width:100%; font-weight:bold; color:#0d47a1; margin-bottom:5px;">📻 Media Autoplay Links Available:</span>
         ''' if any(count > 1 for count in media_groups.values()) else ""}
        """

        # Generate custom layout targets for matching clusters
        for ext, count in media_groups.items():
            if count > 1:
                clean_path = urllib.parse.quote(self.path.rstrip('/'))
                html_content += f'<a class="autoplay-link" href="{clean_path}?autoplay_gallery=true&ext={ext}">▶ Play All {ext.upper()} Loops ({count} items)</a>'

        if any(count > 1 for count in media_groups.values()):
            html_content += "</div>"

        html_content += f"""
        <div class="upload-section">
            <h3>📤 Upload File to This Directory</h3>
            <form method="POST" enctype="multipart/form-data" action="{displaypath}">
                <input type="file" name="file" required style="margin-bottom: 10px;"><br>
                <input type="submit" class="upload-btn" value="Start Uploading">
            </form>
        </div>
        <ul class="file-list">
        """

        if self.path != '/':
            html_content += f"""
            <li class="file-item" style="width: 100%;">
                <a class="file-link up-dir" href=".."><span class="icon">⬆️</span> Go Back Up a Folder</a>
            </li>
            """

        for name in dir_list:
            fullname = os.path.join(path, name)
            displayname = linkname = name
            quoted_name = urllib.parse.quote(linkname)

            if os.path.isdir(fullname):
                displayname = name + "/"
                icon = "📁"
                html_content += f"""
                <li class="file-item">
                    <a class="file-link" href="{quoted_name}/"><span class="icon">{icon}</span> {html.escape(displayname)}</a>
                    <a class="zip-btn" href="{quoted_name}/?download_zip=true">⚡ Download ZIP</a>
                </li>
                """
            else:
                icon = "📄"
                html_content += f"""
                <li class="file-item">
                    <a class="file-link" href="{quoted_name}"><span class="icon">{icon}</span> {html.escape(displayname)}</a>
                </li>
                """

        html_content += """</ul></div></body></html>"""

        encoded = html_content.encode(enc, 'surrogateescape')

        # FIX: Avoid using open() on os.path.join(os.getcwd(), 'temp_dir.html') which crashes or leaks handles.
        # Instead, we use an in-memory stream using io.BytesIO() to completely circumvent disk permissions and file handle locking on Windows.
        import io
        f = io.BytesIO(encoded)

        self.send_response(200)
        self.send_header("Content-type", f"text/html; charset={enc}")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        return f

    def render_autoplay_gallery(self, relative_dir_path, extension):
        """Builds a persistent video/audio slider deck matching exact format groupings."""
        physical_dir = self.translate_path(relative_dir_path)
        try:
            raw_files = os.listdir(physical_dir)
        except Exception as e:
            self.send_error(404, f"{e}Directory issues detected")
            return

        # Isolate matching items
        matching_media = [
            f for f in raw_files
            if os.path.isfile(os.path.join(physical_dir, f)) and f.lower().endswith(extension.lower())
        ]
        matching_media.sort(key=lambda a: a.lower())

        if not matching_media:
            self.send_error(400, "No source matches found for autoplay layout")
            return

        base_url = relative_dir_path.rstrip('/') + '/'
        media_urls = [base_url + urllib.parse.quote(name) for name in matching_media]
        is_audio = extension.lower() in {'.mp3', '.wav', '.ogg'}

        html_response = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Continuous Media Deck</title>
    <style>
        body {{ font-family: 'Segoe UI', sans-serif; background-color: #11141a; color: #e2e8f0; margin: 0; padding: 20px; display: flex; flex-direction: column; align-items: center; }}
        .theatre {{ width: 100%; max-width: 800px; background: #000; border-radius: 8px; overflow: hidden; box-shadow: 0 10px 30px rgba(0,0,0,0.5); margin-bottom: 20px; }}
        video, audio {{ width: 100%; display: block; }}
        audio {{ padding: 15px; background: #222; box-sizing: border-box; }}
        .panel {{ width: 100%; max-width: 800px; background: #1e2530; padding: 20px; border-radius: 8px; box-sizing: border-box; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; }}
        h3 {{ margin: 0; color: #63b3ed; word-break: break-all; }}
        .toggle-btn {{ background: #2b6cb0; border: none; padding: 10px 20px; border-radius: 5px; color: white; cursor: pointer; font-weight: bold; font-size: 0.9rem; }}
        .toggle-btn.active {{ background: #2f855a; }}
        .track-list {{ list-style: none; padding: 0; margin: 15px 0 0 0; max-height: 250px; overflow-y: auto; border: 1px solid #2d3748; border-radius: 5px; }}
        .track-item {{ padding: 12px 15px; cursor: pointer; border-bottom: 1px solid #2d3748; font-size: 0.95rem; color: #cbd5e0; transition: background 0.2s; }}
        .track-item:hover {{ background: #2d3748; }}
        .track-item.playing {{ background: #2c5282; color: white; font-weight: bold; }}
        .back-btn {{ display: inline-block; margin-top: 15px; color: #a0aec0; text-decoration: none; font-size: 0.9rem; }}
    </style>
</head>
<body>

    <div class="theatre">
        {"<audio id='player' controls></audio>" if is_audio else "<video id='player' controls></video>"}
    </div>

    <div class="panel">
        <div class="header">
            <div>
                <span style="font-size:0.8rem; color:#a0aec0; uppercase;">Now Spinning:</span>
                <h3 id="track-title">Loading track...</h3>
            </div>
            <button id="autoplay-toggle" class="toggle-btn active">Autoplay: ON</button>
        </div>

        <ul class="track-list">
            {"".join(f'<li class="track-item" onclick="jumpToTrack({idx})">🎵 {html.escape(name)}</li>' for idx, name in enumerate(matching_media))}
        </ul>
        <a class="back-btn" href="{html.escape(relative_dir_path)}">⬅ Back to Folder Explorer</a>
    </div>

    <script>
        const playlist = {str(media_urls)};
        const trackNames = {str(matching_media)};
        let currentIndex = 0;
        let autoplayEnabled = true;

        const player = document.getElementById('player');
        const trackTitle = document.getElementById('track-title');
        const toggleBtn = document.getElementById('autoplay-toggle');
        const items = document.querySelectorAll('.track-item');

        toggleBtn.addEventListener('click', () => {{
            autoplayEnabled = !autoplayEnabled;
            if (autoplayEnabled) {{
                toggleBtn.textContent = "Autoplay: ON";
                toggleBtn.classList.add('active');
            }} else {{
                toggleBtn.textContent = "Autoplay: OFF";
                toggleBtn.classList.remove('active');
            }}
        }});

        function loadTrack(index) {{
            if(index < 0 || index >= playlist.length) return;
            currentIndex = index;

            // Manage highlight classes
            items.forEach((item, idx) => {{
                if(idx === index) item.classList.add('playing');
                else item.classList.remove('playing');
            }});

            trackTitle.textContent = trackNames[index];
            player.src = playlist[index];
            player.load();
            player.play().catch(e => console.log("Playback interaction placeholder triggered."));
        }}

        function jumpToTrack(index) {{
            loadTrack(index);
        }}

        player.addEventListener('ended', () => {{
            if (autoplayEnabled) {{
                let nextIndex = currentIndex + 1;
                if (nextIndex < playlist.length) {{
                    loadTrack(nextIndex);
                }} else {{
                    console.log("End of cluster array list reached.");
                }}
            }}
        }});

        // Initialize first stream item on startup
        loadTrack(0);
    </script>
</body>
</html>
"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html_response.encode('utf-8'))

def print_beginner_guide():
    guide = (
        "\n"
        "\x1b[104m\x1b[37m  === HOW TO CONNECT FROM OTHER DEVICES ===  \x1b[0m\n"
        "1. Make sure your other device (phone/tablet/laptop) is on the \x1b[1mSAME Wi-Fi network\x1b[0m as this computer.\n"
        "2. Open a web browser on that device (like Chrome or Safari).\n"
        "3. Type one of the \x1b[92mhttps://...\x1b[0m web addresses listed above exactly as shown into the search bar.\n"
        "\n"
        "\x1b[101m\x1b[37m  ⚠️ IMPORTANT: FIXING THE BROWSER WARNING ⚠️  \x1b[0m\n"
        "Because this is a private home server, your browser will show a scary warning that says:\n"
        "   \x1b[91m\"Your connection is not private\" or \"Potential Security Risk Ahead\"\x1b[0m\n"
        "Don't worry! This is normal. To bypass it and see your files:\n"
        "   • On Google Chrome: Click \x1b[1m\"Advanced\"\x1b[0m then click \x1b[1m\"Proceed to... (unsafe)\"\x1b[0m.\n"
        "   • On Safari/Apple: Click \x1b[1m\"Show Details\"\x1b[0m then click \x1b[1m\"Visit this website\"\x1b[0m.\n"
        "   • On Firefox: Click \x1b[1m\"Advanced\"\x1b[0m then click \x1b[1m\"Accept the Risk and Continue\"\x1b[0m.\n"
        "\n"
        "4. Log in using the \x1b[94mUsername\x1b[0m and \x1b[94mPassword\x1b[0m printed below!\n"
        "==============================================\n"
    )
    print(guide)

def get_gateway(port, folder=None):
    if folder is None:
        folder = [r'D:\\', "/storage/emulated/0"]

    # FIX: Safely determine commands instead of crashing due to uninstalled or unrecognized platform tools
    import sys
    is_windows = os.name == 'nt'
    command = ["ipconfig"] if is_windows else ["ifconfig"]

    print("\n\x1b[94m[Looking up your local server addresses...]\x1b[0m")
    print("\n\x1b[94m(Use these ONLY on this specific computer)")
    print(f"\x1b[92mURL:\thttps://localhost:{port}/ \x1b[0m")
    print(f"\x1b[92mURL:\thttps://127.0.0.1:{port}/ \x1b[0m")

    if is_windows:
        target_folder = folder[0] if isinstance(folder, list) else folder
        if os.path.exists(target_folder):
            os.chdir(target_folder)

        try:
            raw_output = run(command)
            links = [
                x.split(":")[1].strip() for x in raw_output.split("\n")
                if "IPv4 Address" in x
            ]
            if links:
                print(f"\x1b[92mURL:\thttps://{links[0]}:{port}/ \x1b[0m")
                print("\n\x1b[94m(For all devices)")
                if len(links) >= 2:
                    print(f"\x1b[92mURL:\thttps://{links[1]}:{port}/")
        except Exception:
            pass
        print("\x1b[92mURL:\thttps://magundaian.com/ (include :PORT if port is not 443)")
    else:
        target_folder = folder[1] if isinstance(folder, list) else folder
        if os.path.exists(target_folder):
            os.chdir(target_folder)
        try:
            raw_output = run(command)
            links = [
                x.split()[1].strip() for x in raw_output.split("\n")
                if "inet" in x
            ]
            print("\n\x1b[94m(For all devices)")
            if len(links) > 1:
                print(f"\x1b[92mURL:\thttps://{links[1]}:{port}/")
        except Exception:
            pass

def main(host=HOST, port=PORT, custom_folder=None):
    if custom_folder:
        folder = custom_folder
    else:
        folder = [r'D:/', "/storage/emulated/0"]
    cert_file = check_or_create_certs()
    while True:
        try:
            server = HS((host, port), SecureAuthHandler)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certfile=cert_file, keyfile=cert_file)
            server.socket = context.wrap_socket(server.socket, server_side=True)
        except OSError:
            port += 1
            PORT = port
            continue

        get_gateway(port, folder)
        print_beginner_guide()
        print(f'Serving SECURELY on https://{host}:{port}')
        print(f'Credentials -> Username: \x1b[1m{USERNAME}\x1b[0m | Password: \x1b[1m{PASSWORD}\x1b[0m')
        print("\x1b[93m[INFO] Press Ctrl+C to change the folder or stop the server.\x1b[0m\n")

        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.server_close()
            print("\n\n\x1b[92mServer paused via Keyboard Interrupt.\x1b[0m")
            value = input("Change drive or folder to (or type 'exit' to quit or 'home'): ").strip()
            if value.lower() == "exit":
                print("Exiting server...")
                import sys
                sys.exit()
            elif value.lower() == "home":
                new_folder = [r"C:\Users\CF-53\Desktop", "/storage/emulated/0/Download/"]
            elif os.path.exists(value) and value != "":
                new_folder = value
            else:
                print("\x1b[91mInvalid folder or empty input. Keeping current folder.\x1b[0m")
                new_folder = folder
            os.system("cls" if os.name == "nt" else "reset&clear")
            print("\x1b[94mRestarting server with new settings...\x1b[0m\n")
            main(host, port, custom_folder=new_folder)

if __name__ == "__main__":
    main()
