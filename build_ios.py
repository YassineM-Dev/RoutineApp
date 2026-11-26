import os
import shutil
from PIL import Image


def make_ios_icon(logo_img, size):
    bg = Image.new('RGBA', (size, size), (17, 24, 39, 255))
    resized = logo_img.resize((size, size), Image.Resampling.LANCZOS)
    bg.alpha_composite(resized, (0, 0))
    return bg.convert('RGB')


def save_png_safe(im, path):
    tmp = path + '.tmp'
    im.save(tmp, 'PNG', optimize=True)
    os.replace(tmp, path)


def build_ios_assets():
    logo = Image.open('logo.png').convert('RGBA')
    save_png_safe(make_ios_icon(logo, 180), 'ios_pwa/apple-touch-icon.png')
    save_png_safe(make_ios_icon(logo, 512), 'ios_pwa/icon-512.png')
    save_png_safe(
        make_ios_icon(logo, 1024),
        'src/ios/JoyboyRoutine/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png'
    )

    with open('src/web/index.html', 'r', encoding='utf-8') as f:
        html = f.read()

    old_vp = '<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">'
    ios_head = (
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-status-bar-style" content="default">\n'
        '<meta name="apple-mobile-web-app-title" content="Daily Routine Manager">\n'
        '<meta name="theme-color" content="#FFFFFF">\n'
        '<link rel="apple-touch-icon" sizes="180x180" href="apple-touch-icon.png">\n'
        '<link rel="manifest" href="manifest.json">'
    )
    assert old_vp in html, 'Viewport tag not found'
    html = html.replace(old_vp, ios_head, 1)

    old_body_css = (
        "  body {\n"
        "    background: #FFFFFF;\n"
        "    color: #111827;\n"
        "    font-family: 'Segoe UI', Tahoma, system-ui, sans-serif;\n"
        "    min-height: 100vh;\n"
        "  }"
    )
    new_body_css = (
        "  body {\n"
        "    background: #FFFFFF;\n"
        "    color: #111827;\n"
        "    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Tahoma, system-ui, sans-serif;\n"
        "    min-height: 100vh;\n"
        "    padding-top: env(safe-area-inset-top);\n"
        "    padding-bottom: env(safe-area-inset-bottom);\n"
        "  }"
    )
    assert old_body_css in html, 'Body CSS block not found'
    html = html.replace(old_body_css, new_body_css, 1)

    sw_code = (
        "if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {\n"
        "  navigator.serviceWorker.register('./sw.js').catch(() => {});\n"
        "}\n"
        "render();"
    )
    html = html.replace('render();', sw_code, 1)

    with open('ios_pwa/index.html', 'w', encoding='utf-8') as f:
        f.write(html)

    shutil.copyfile('ios_pwa/index.html', 'src/ios/JoyboyRoutine/index.html')

    expected = [
        'ios_pwa/index.html',
        'ios_pwa/apple-touch-icon.png',
        'ios_pwa/icon-512.png',
        'ios_pwa/manifest.json',
        'ios_pwa/sw.js',
        'Install_On_iPhone.bat',
        'ios_installer_server.py',
        'src/ios/JoyboyRoutine/JoyboyRoutineApp.swift',
        'src/ios/JoyboyRoutine/Info.plist',
        'src/ios/JoyboyRoutine/index.html',
        'src/ios/JoyboyRoutine/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png',
        'src/ios/project.yml',
        '.github/workflows/build-ios-ipa.yml',
    ]
    for p in expected:
        assert os.path.exists(p), f'Missing {p}'
        print(f'[OK] {p} ({os.path.getsize(p)} bytes)')


if __name__ == '__main__':
    build_ios_assets()
