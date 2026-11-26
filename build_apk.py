import os
import struct
import zlib
import hashlib
import base64
import datetime
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.serialization import pkcs7


# ==============================================================================
# 1. BINARY ANDROID MANIFEST (AXML) & RESOURCES.ARSC GENERATOR
# ==============================================================================
def build_string_pool_utf16(strings):
    offsets = []
    str_data = bytearray()
    for s in strings:
        offsets.append(len(str_data))
        encoded = s.encode('utf-16le')
        char_len = len(s)
        str_data.extend(struct.pack('<H', char_len))
        str_data.extend(encoded)
        str_data.extend(b'\x00\x00')
    while len(str_data) % 4 != 0:
        str_data.append(0)

    header_size = 28
    strings_start = header_size + len(strings) * 4
    total_size = strings_start + len(str_data)

    chunk = bytearray()
    chunk.extend(struct.pack('<HHI', 0x0001, header_size, total_size))
    chunk.extend(struct.pack('<IIIII', len(strings), 0, 0, strings_start, 0))
    for off in offsets:
        chunk.extend(struct.pack('<I', off))
    chunk.extend(str_data)
    return bytes(chunk)


def build_android_manifest():
    # Strictly sorted by Android attribute resource ID
    res_attr_pairs = [
        ("theme",               0x01010000),
        ("label",               0x01010001),
        ("icon",                0x01010002),
        ("name",                0x01010003),
        ("exported",            0x01010010),
        ("configChanges",       0x0101001f),
        ("minSdkVersion",       0x0101020c),
        ("versionCode",         0x0101021b),
        ("versionName",         0x0101021c),
        ("targetSdkVersion",    0x01010270),
        ("hardwareAccelerated", 0x010102d3),
    ]
    other_strings = [
        "android",
        "http://schemas.android.com/apk/res/android",
        "manifest",
        "package",
        "com.dailyroutine.manager",
        "6.0.0",
        "uses-sdk",
        "application",
        "Daily Routine Manager",
        "activity",
        "com.dailyroutine.manager.MainActivity",
        "intent-filter",
        "action",
        "android.intent.action.MAIN",
        "category",
        "android.intent.category.LAUNCHER",
    ]

    all_strings = [p[0] for p in res_attr_pairs] + other_strings
    s_idx = {s: i for i, s in enumerate(all_strings)}
    NULL_STR = 0xFFFFFFFF

    sp_chunk = build_string_pool_utf16(all_strings)

    res_ids = [p[1] for p in res_attr_pairs]
    rm_size = 8 + len(res_ids) * 4
    rm_chunk = bytearray(struct.pack('<HHI', 0x0180, 8, rm_size))
    for rid in res_ids:
        rm_chunk.extend(struct.pack('<I', rid))

    def start_ns(prefix_s, uri_s, line=1):
        return struct.pack('<HHIIIII', 0x0100, 16, 24, line, NULL_STR, s_idx[prefix_s], s_idx[uri_s])

    def end_ns(prefix_s, uri_s, line=1):
        return struct.pack('<HHIIIII', 0x0101, 16, 24, line, NULL_STR, s_idx[prefix_s], s_idx[uri_s])

    def make_attr(ns_s, name_s, raw_s, val_type, val_data):
        ns_i = s_idx[ns_s] if ns_s else NULL_STR
        name_i = s_idx[name_s]
        raw_i = s_idx[raw_s] if raw_s is not None else NULL_STR
        return struct.pack('<IIIHBBI', ns_i, name_i, raw_i, 8, 0, val_type, val_data)

    def start_elem(name_s, attrs, line=1):
        attr_bytes = b''.join(attrs)
        total = 36 + len(attr_bytes)
        hdr = struct.pack('<HHIIIIIHHHHHH',
            0x0102, 16, total, line, NULL_STR,
            NULL_STR, s_idx[name_s],
            20, 20, len(attrs), 0, 0, 0
        )
        return hdr + attr_bytes

    def end_elem(name_s, line=1):
        return struct.pack('<HHIIIII', 0x0103, 16, 24, line, NULL_STR, NULL_STR, s_idx[name_s])

    TYPE_REFERENCE = 0x01
    TYPE_STRING    = 0x03
    TYPE_INT_DEC   = 0x10
    TYPE_INT_HEX   = 0x11
    TYPE_INT_BOOL  = 0x12

    NS = "http://schemas.android.com/apk/res/android"

    xml_nodes = bytearray()
    xml_nodes.extend(start_ns("android", NS, 2))

    # <manifest>
    xml_nodes.extend(start_elem("manifest", [
        make_attr(NS,   "versionCode", None,                       TYPE_INT_DEC, 6),
        make_attr(NS,   "versionName", "6.0.0",                    TYPE_STRING,  s_idx["6.0.0"]),
        make_attr(None, "package",     "com.dailyroutine.manager", TYPE_STRING,  s_idx["com.dailyroutine.manager"]),
    ], 2))

    # <uses-sdk android:minSdkVersion="21" android:targetSdkVersion="29" />
    xml_nodes.extend(start_elem("uses-sdk", [
        make_attr(NS, "minSdkVersion",    None, TYPE_INT_DEC, 21),
        make_attr(NS, "targetSdkVersion", None, TYPE_INT_DEC, 29),
    ], 5))
    xml_nodes.extend(end_elem("uses-sdk", 5))

    # <application> (@android:style/Theme.Light.NoTitleBar = 0x0103000d)
    xml_nodes.extend(start_elem("application", [
        make_attr(NS, "theme",               None,                    TYPE_REFERENCE, 0x0103000d),
        make_attr(NS, "label",               "Daily Routine Manager", TYPE_STRING,    s_idx["Daily Routine Manager"]),
        make_attr(NS, "icon",                None,                    TYPE_REFERENCE, 0x7f010000),
        make_attr(NS, "hardwareAccelerated", None,                    TYPE_INT_BOOL,  0xFFFFFFFF),
    ], 8))

    # <activity>
    xml_nodes.extend(start_elem("activity", [
        make_attr(NS, "label",         "Daily Routine Manager",                TYPE_STRING,   s_idx["Daily Routine Manager"]),
        make_attr(NS, "name",          "com.dailyroutine.manager.MainActivity", TYPE_STRING,  s_idx["com.dailyroutine.manager.MainActivity"]),
        make_attr(NS, "exported",      None,                                   TYPE_INT_BOOL, 0xFFFFFFFF),
        make_attr(NS, "configChanges", None,                                   TYPE_INT_HEX,  0x000004a0),
    ], 10))

    # <intent-filter>
    xml_nodes.extend(start_elem("intent-filter", [], 12))
    xml_nodes.extend(start_elem("action", [
        make_attr(NS, "name", "android.intent.action.MAIN", TYPE_STRING, s_idx["android.intent.action.MAIN"]),
    ], 13))
    xml_nodes.extend(end_elem("action", 13))
    xml_nodes.extend(start_elem("category", [
        make_attr(NS, "name", "android.intent.category.LAUNCHER", TYPE_STRING, s_idx["android.intent.category.LAUNCHER"]),
    ], 14))
    xml_nodes.extend(end_elem("category", 14))
    xml_nodes.extend(end_elem("intent-filter", 15))

    xml_nodes.extend(end_elem("activity", 16))
    xml_nodes.extend(end_elem("application", 17))
    xml_nodes.extend(end_elem("manifest", 18))
    xml_nodes.extend(end_ns("android", NS, 18))

    body = sp_chunk + rm_chunk + xml_nodes
    axml_header = struct.pack('<HHI', 0x0003, 8, 8 + len(body))
    return axml_header + body


def build_resources_arsc():
    global_sp = build_string_pool_utf16(["res/drawable/icon.png", "Daily Routine Manager"])
    type_sp = build_string_pool_utf16(["drawable", "string"])
    key_sp = build_string_pool_utf16(["icon", "app_name"])

    ts_drawable = struct.pack('<HHIBBHI', 0x0202, 16, 20, 1, 0, 0, 1) + struct.pack('<I', 0)

    config_28 = struct.pack('<I', 28) + (b'\x00' * 24)
    entry_drawable = struct.pack('<HHIHBBI', 8, 0, 0, 8, 0, 0x03, 0)
    entries_start = 48 + 4
    t_drawable = (
        struct.pack('<HHIBBHII', 0x0201, 48, entries_start + len(entry_drawable), 1, 0, 0, 1, entries_start)
        + config_28
        + struct.pack('<I', 0)
        + entry_drawable
    )

    ts_string = struct.pack('<HHIBBHI', 0x0202, 16, 20, 2, 0, 0, 1) + struct.pack('<I', 0)
    entry_string = struct.pack('<HHIHBBI', 8, 0, 1, 8, 0, 0x03, 1)
    t_string = (
        struct.pack('<HHIBBHII', 0x0201, 48, entries_start + len(entry_string), 2, 0, 0, 1, entries_start)
        + config_28
        + struct.pack('<I', 0)
        + entry_string
    )

    pkg_hdr_size = 288
    pkg_name_utf16 = "com.dailyroutine.manager".encode('utf-16le').ljust(256, b'\x00')
    type_strings_offset = pkg_hdr_size
    key_strings_offset = pkg_hdr_size + len(type_sp)
    pkg_body = type_sp + key_sp + ts_drawable + t_drawable + ts_string + t_string
    pkg_total_size = pkg_hdr_size + len(pkg_body)

    pkg_hdr = (
        struct.pack('<HHI', 0x0200, pkg_hdr_size, pkg_total_size)
        + struct.pack('<I', 0x7f)
        + pkg_name_utf16
        + struct.pack('<IIIII', type_strings_offset, 2, key_strings_offset, 2, 0)
    )
    pkg_chunk = pkg_hdr + pkg_body

    table_total = 12 + len(global_sp) + len(pkg_chunk)
    table_hdr = struct.pack('<HHII', 0x0002, 12, table_total, 1)
    return table_hdr + global_sp + pkg_chunk


# ==============================================================================
# 2. DALVIK BYTECODE (CLASSES.DEX) GENERATOR
# ==============================================================================
def uleb128(val):
    out = bytearray()
    while True:
        b = val & 0x7f
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def build_classes_dex():
    strings = sorted([
        "<init>",
        "I",
        "L",
        "Landroid/app/Activity;",
        "Landroid/content/Context;",
        "Landroid/os/Bundle;",
        "Landroid/view/View;",
        "Landroid/webkit/WebChromeClient;",
        "Landroid/webkit/WebSettings;",
        "Landroid/webkit/WebView;",
        "Landroid/webkit/WebViewClient;",
        "Lcom/dailyroutine/manager/MainActivity;",
        "Ljava/lang/String;",
        "MainActivity.java",
        "V",
        "VI",
        "VL",
        "VZ",
        "Z",
        "canGoBack",
        "file:///android_asset/index.html",
        "getSettings",
        "goBack",
        "loadUrl",
        "onBackPressed",
        "onCreate",
        "setAllowFileAccess",
        "setBackgroundColor",
        "setContentView",
        "setDomStorageEnabled",
        "setJavaScriptEnabled",
        "setWebChromeClient",
        "setWebViewClient",
        "webView",
    ])
    s_map = {s: i for i, s in enumerate(strings)}

    type_names = sorted([
        "I",
        "Landroid/app/Activity;",
        "Landroid/content/Context;",
        "Landroid/os/Bundle;",
        "Landroid/view/View;",
        "Landroid/webkit/WebChromeClient;",
        "Landroid/webkit/WebSettings;",
        "Landroid/webkit/WebView;",
        "Landroid/webkit/WebViewClient;",
        "Lcom/dailyroutine/manager/MainActivity;",
        "Ljava/lang/String;",
        "V",
        "Z",
    ], key=lambda x: s_map[x])
    t_map = {t: i for i, t in enumerate(type_names)}

    raw_protos = [
        ("V",  "V", ()),
        ("VL", "V", ("Landroid/content/Context;",)),
        ("VL", "V", ("Landroid/os/Bundle;",)),
        ("VL", "V", ("Landroid/view/View;",)),
        ("VL", "V", ("Landroid/webkit/WebChromeClient;",)),
        ("VL", "V", ("Landroid/webkit/WebViewClient;",)),
        ("VL", "V", ("Ljava/lang/String;",)),
        ("VI", "V", ("I",)),
        ("VZ", "V", ("Z",)),
        ("L",  "Landroid/webkit/WebSettings;", ()),
        ("Z",  "Z", ()),
    ]
    protos = sorted(raw_protos, key=lambda p: (t_map[p[1]], tuple(t_map[x] for x in p[2])))
    p_map = {(p[1], p[2]): i for i, p in enumerate(protos)}

    fields = [
        ("Lcom/dailyroutine/manager/MainActivity;", "Landroid/webkit/WebView;", "webView")
    ]

    raw_methods = [
        ("Landroid/app/Activity;",            ("V", ()),                                    "<init>"),
        ("Landroid/app/Activity;",            ("V", ("Landroid/os/Bundle;",)),              "onCreate"),
        ("Landroid/app/Activity;",            ("V", ()),                                    "onBackPressed"),
        ("Landroid/app/Activity;",            ("V", ("Landroid/view/View;",)),              "setContentView"),
        ("Landroid/webkit/WebChromeClient;",  ("V", ()),                                    "<init>"),
        ("Landroid/webkit/WebSettings;",      ("V", ("Z",)),                                "setAllowFileAccess"),
        ("Landroid/webkit/WebSettings;",      ("V", ("Z",)),                                "setDomStorageEnabled"),
        ("Landroid/webkit/WebSettings;",      ("V", ("Z",)),                                "setJavaScriptEnabled"),
        ("Landroid/webkit/WebView;",          ("V", ("Landroid/content/Context;",)),        "<init>"),
        ("Landroid/webkit/WebView;",          ("Z", ()),                                    "canGoBack"),
        ("Landroid/webkit/WebView;",          ("Landroid/webkit/WebSettings;", ()),         "getSettings"),
        ("Landroid/webkit/WebView;",          ("V", ()),                                    "goBack"),
        ("Landroid/webkit/WebView;",          ("V", ("Ljava/lang/String;",)),               "loadUrl"),
        ("Landroid/webkit/WebView;",          ("V", ("I",)),                                "setBackgroundColor"),
        ("Landroid/webkit/WebView;",          ("V", ("Landroid/webkit/WebChromeClient;",)), "setWebChromeClient"),
        ("Landroid/webkit/WebView;",          ("V", ("Landroid/webkit/WebViewClient;",)),   "setWebViewClient"),
        ("Landroid/webkit/WebViewClient;",    ("V", ()),                                    "<init>"),
        ("Lcom/dailyroutine/manager/MainActivity;", ("V", ()),                                    "<init>"),
        ("Lcom/dailyroutine/manager/MainActivity;", ("V", ()),                                    "onBackPressed"),
        ("Lcom/dailyroutine/manager/MainActivity;", ("V", ("Landroid/os/Bundle;",)),              "onCreate"),
    ]
    methods = sorted(raw_methods, key=lambda m: (t_map[m[0]], s_map[m[2]], p_map[m[1]]))
    m_map = {(m[0], m[2], m[1]): i for i, m in enumerate(methods)}

    m_act_init = m_map[("Landroid/app/Activity;", "<init>", ("V", ()))]
    insns_init = struct.pack('<HHH', 0x1070, m_act_init, 0x0000) + struct.pack('<H', 0x000e)
    code_init = struct.pack('<HHHHII', 1, 1, 1, 0, 0, len(insns_init) // 2) + insns_init
    if len(code_init) % 4 != 0:
        code_init += b'\x00\x00'

    f_webview = 0
    m_can_go_back = m_map[("Landroid/webkit/WebView;", "canGoBack", ("Z", ()))]
    m_go_back     = m_map[("Landroid/webkit/WebView;", "goBack", ("V", ()))]
    m_super_back  = m_map[("Landroid/app/Activity;", "onBackPressed", ("V", ()))]

    insns_back = (
        struct.pack('<HH', 0x1054, f_webview) +
        struct.pack('<HH', 0x0038, 14) +
        struct.pack('<HHH', 0x106e, m_can_go_back, 0x0000) +
        struct.pack('<H', 0x000a) +
        struct.pack('<HH', 0x0038, 8) +
        struct.pack('<HH', 0x1054, f_webview) +
        struct.pack('<HHH', 0x106e, m_go_back, 0x0000) +
        struct.pack('<H', 0x000e) +
        struct.pack('<HHH', 0x106f, m_super_back, 0x0001) +
        struct.pack('<H', 0x000e)
    )
    code_back = struct.pack('<HHHHII', 2, 1, 1, 0, 0, len(insns_back) // 2) + insns_back
    if len(code_back) % 4 != 0:
        code_back += b'\x00\x00'

    m_super_oncreate = m_map[("Landroid/app/Activity;", "onCreate", ("V", ("Landroid/os/Bundle;",)))]
    t_webview        = t_map["Landroid/webkit/WebView;"]
    m_wv_init        = m_map[("Landroid/webkit/WebView;", "<init>", ("V", ("Landroid/content/Context;",)))]
    m_wv_bg          = m_map[("Landroid/webkit/WebView;", "setBackgroundColor", ("V", ("I",)))]
    m_wv_settings    = m_map[("Landroid/webkit/WebView;", "getSettings", ("Landroid/webkit/WebSettings;", ()))]
    m_ws_js          = m_map[("Landroid/webkit/WebSettings;", "setJavaScriptEnabled", ("V", ("Z",)))]
    m_ws_dom         = m_map[("Landroid/webkit/WebSettings;", "setDomStorageEnabled", ("V", ("Z",)))]
    m_ws_file        = m_map[("Landroid/webkit/WebSettings;", "setAllowFileAccess", ("V", ("Z",)))]
    t_wvclient       = t_map["Landroid/webkit/WebViewClient;"]
    m_wvc_init       = m_map[("Landroid/webkit/WebViewClient;", "<init>", ("V", ()))]
    m_wv_setclient   = m_map[("Landroid/webkit/WebView;", "setWebViewClient", ("V", ("Landroid/webkit/WebViewClient;",)))]
    t_wchrome        = t_map["Landroid/webkit/WebChromeClient;"]
    m_wcc_init       = m_map[("Landroid/webkit/WebChromeClient;", "<init>", ("V", ()))]
    m_wv_setchrome   = m_map[("Landroid/webkit/WebView;", "setWebChromeClient", ("V", ("Landroid/webkit/WebChromeClient;",)))]
    m_set_content    = m_map[("Landroid/app/Activity;", "setContentView", ("V", ("Landroid/view/View;",)))]
    s_url            = s_map["file:///android_asset/index.html"]
    m_wv_loadurl     = m_map[("Landroid/webkit/WebView;", "loadUrl", ("V", ("Ljava/lang/String;",)))]

    insns_oncreate = (
        struct.pack('<HHH', 0x206f, m_super_oncreate, 0x0043) +
        struct.pack('<HH', 0x0022, t_webview) +
        struct.pack('<HHH', 0x2070, m_wv_init, 0x0030) +
        struct.pack('<HH', 0x305b, f_webview) +
        struct.pack('<HI', 0x0114, 0xFFF5F7FA) +
        struct.pack('<HHH', 0x206e, m_wv_bg, 0x0010) +
        struct.pack('<HHH', 0x106e, m_wv_settings, 0x0000) +
        struct.pack('<H', 0x010c) +
        struct.pack('<H', 0x1212) +
        struct.pack('<HHH', 0x206e, m_ws_js, 0x0021) +
        struct.pack('<HHH', 0x206e, m_ws_dom, 0x0021) +
        struct.pack('<HHH', 0x206e, m_ws_file, 0x0021) +
        struct.pack('<HH', 0x0222, t_wvclient) +
        struct.pack('<HHH', 0x1070, m_wvc_init, 0x0002) +
        struct.pack('<HHH', 0x206e, m_wv_setclient, 0x0020) +
        struct.pack('<HH', 0x0222, t_wchrome) +
        struct.pack('<HHH', 0x1070, m_wcc_init, 0x0002) +
        struct.pack('<HHH', 0x206e, m_wv_setchrome, 0x0020) +
        struct.pack('<HHH', 0x206e, m_set_content, 0x0003) +
        struct.pack('<HH', 0x011a, s_url) +
        struct.pack('<HHH', 0x206e, m_wv_loadurl, 0x0010) +
        struct.pack('<H', 0x000e)
    )
    code_oncreate = struct.pack('<HHHHII', 5, 2, 2, 0, 0, len(insns_oncreate) // 2) + insns_oncreate
    if len(code_oncreate) % 4 != 0:
        code_oncreate += b'\x00\x00'

    header_off = 0
    string_ids_off = 0x70
    type_ids_off   = string_ids_off + len(strings) * 4
    proto_ids_off  = type_ids_off + len(type_names) * 4
    field_ids_off  = proto_ids_off + len(protos) * 12
    method_ids_off = field_ids_off + len(fields) * 8
    class_defs_off = method_ids_off + len(methods) * 8
    data_off       = class_defs_off + 32

    data = bytearray()
    def align4():
        while len(data) % 4 != 0:
            data.append(0)

    unique_param_tuples = []
    for p in protos:
        if p[2] and p[2] not in unique_param_tuples:
            unique_param_tuples.append(p[2])

    type_list_offsets = {}
    type_lists_start = data_off
    for pt in unique_param_tuples:
        align4()
        type_list_offsets[pt] = data_off + len(data)
        data.extend(struct.pack('<I', len(pt)))
        for t_str in pt:
            data.extend(struct.pack('<H', t_map[t_str]))

    align4()
    code_items_start = data_off + len(data)
    off_code_init = data_off + len(data)
    data.extend(code_init)
    align4()
    off_code_back = data_off + len(data)
    data.extend(code_back)
    align4()
    off_code_oncreate = data_off + len(data)
    data.extend(code_oncreate)

    string_data_start = data_off + len(data)
    string_data_offsets = []
    for s in strings:
        string_data_offsets.append(data_off + len(data))
        utf8 = s.encode('utf-8')
        data.extend(uleb128(len(s)))
        data.extend(utf8)
        data.append(0)

    class_data_off = data_off + len(data)
    m_main_init     = m_map[("Lcom/dailyroutine/manager/MainActivity;", "<init>", ("V", ()))]
    m_main_back     = m_map[("Lcom/dailyroutine/manager/MainActivity;", "onBackPressed", ("V", ()))]
    m_main_oncreate = m_map[("Lcom/dailyroutine/manager/MainActivity;", "onCreate", ("V", ("Landroid/os/Bundle;",)))]

    virtual_methods = sorted([
        (m_main_back,     0x0001, off_code_back),
        (m_main_oncreate, 0x0004, off_code_oncreate),
    ], key=lambda x: x[0])

    class_data_bytes = bytearray()
    class_data_bytes.extend(uleb128(0))
    class_data_bytes.extend(uleb128(1))
    class_data_bytes.extend(uleb128(1))
    class_data_bytes.extend(uleb128(2))
    class_data_bytes.extend(uleb128(0))
    class_data_bytes.extend(uleb128(0x0002))
    class_data_bytes.extend(uleb128(m_main_init))
    class_data_bytes.extend(uleb128(0x10001))
    class_data_bytes.extend(uleb128(off_code_init))

    prev_m = 0
    for m_idx, acc_flags, c_off in virtual_methods:
        class_data_bytes.extend(uleb128(m_idx - prev_m))
        class_data_bytes.extend(uleb128(acc_flags))
        class_data_bytes.extend(uleb128(c_off))
        prev_m = m_idx

    data.extend(class_data_bytes)

    align4()
    map_off = data_off + len(data)
    map_items = [
        (0x0000, 1, header_off),
        (0x0001, len(strings), string_ids_off),
        (0x0002, len(type_names), type_ids_off),
        (0x0003, len(protos), proto_ids_off),
        (0x0004, len(fields), field_ids_off),
        (0x0005, len(methods), method_ids_off),
        (0x0006, 1, class_defs_off),
        (0x1001, len(unique_param_tuples), type_lists_start),
        (0x2001, 3, code_items_start),
        (0x2002, len(strings), string_data_start),
        (0x2000, 1, class_data_off),
        (0x1000, 1, map_off),
    ]
    data.extend(struct.pack('<I', len(map_items)))
    for m_type, m_size, m_offset in map_items:
        data.extend(struct.pack('<HHII', m_type, 0, m_size, m_offset))

    tables = bytearray()
    for off in string_data_offsets:
        tables.extend(struct.pack('<I', off))
    for t_str in type_names:
        tables.extend(struct.pack('<I', s_map[t_str]))
    for shorty, ret_t, params in protos:
        p_off = type_list_offsets.get(params, 0)
        tables.extend(struct.pack('<III', s_map[shorty], t_map[ret_t], p_off))
    for c_t, f_t, n_s in fields:
        tables.extend(struct.pack('<HHI', t_map[c_t], t_map[f_t], s_map[n_s]))
    for c_t, p_k, n_s in methods:
        tables.extend(struct.pack('<HHI', t_map[c_t], p_map[p_k], s_map[n_s]))

    tables.extend(struct.pack('<IIIIIIII',
        t_map["Lcom/dailyroutine/manager/MainActivity;"],
        0x0001,
        t_map["Landroid/app/Activity;"],
        0,
        s_map["MainActivity.java"],
        0,
        class_data_off,
        0
    ))

    file_size = data_off + len(data)
    data_size = len(data)

    hdr_tail = struct.pack('<IIIIIIIIIIIIIIIIIIII',
        file_size,
        0x70,
        0x12345678,
        0, 0,
        map_off,
        len(strings), string_ids_off,
        len(type_names), type_ids_off,
        len(protos), proto_ids_off,
        len(fields), field_ids_off,
        len(methods), method_ids_off,
        1, class_defs_off,
        data_size, data_off
    )

    body_for_sha = hdr_tail + tables + data
    sha1_digest = hashlib.sha1(body_for_sha).digest()
    body_for_adler = sha1_digest + body_for_sha
    adler = zlib.adler32(body_for_adler) & 0xFFFFFFFF

    return b'dex\n035\x00' + struct.pack('<I', adler) + body_for_adler


# ==============================================================================
# 3. ZIPALIGNED ZIP BUILDER + APK SIGNATURE SCHEME V1 & V2 SIGNER
# ==============================================================================
def generate_signing_key_and_cert():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "TN"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Daily Routine Manager"),
        x509.NameAttribute(NameOID.COMMON_NAME, "Daily Routine Manager"),
    ])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .sign(key, hashes.SHA256())
    )
    return key, cert


def build_v1_signature_files(entries_dict, key, cert):
    main_section = "Manifest-Version: 1.0\r\nCreated-By: 1.0 (Android)\r\n\r\n"
    mf_sections = [main_section]
    sf_blocks = []

    for name, raw_bytes in entries_dict.items():
        d_b64 = base64.b64encode(hashlib.sha256(raw_bytes).digest()).decode('ascii')
        section = f"Name: {name}\r\nSHA-256-Digest: {d_b64}\r\n\r\n"
        mf_sections.append(section)

        sec_d_b64 = base64.b64encode(hashlib.sha256(section.encode('utf-8')).digest()).decode('ascii')
        sf_blocks.append(f"Name: {name}\r\nSHA-256-Digest: {sec_d_b64}\r\n\r\n")

    manifest_mf = "".join(mf_sections).encode('utf-8')
    main_attrs_d_b64 = base64.b64encode(hashlib.sha256(main_section.encode('utf-8')).digest()).decode('ascii')
    main_d_b64 = base64.b64encode(hashlib.sha256(manifest_mf).digest()).decode('ascii')

    cert_sf = (
        f"Signature-Version: 1.0\r\n"
        f"Created-By: 1.0 (Android)\r\n"
        f"SHA-256-Digest-Manifest: {main_d_b64}\r\n"
        f"SHA-256-Digest-Manifest-Main-Attributes: {main_attrs_d_b64}\r\n"
        f"X-Android-APK-Signed: 2\r\n\r\n"
        + "".join(sf_blocks)
    ).encode('utf-8')

    cert_rsa = (
        pkcs7.PKCS7SignatureBuilder()
        .set_data(cert_sf)
        .add_signer(cert, key, hashes.SHA256())
        .sign(
            serialization.Encoding.DER,
            [
                pkcs7.PKCS7Options.DetachedSignature,
                pkcs7.PKCS7Options.Binary,
                pkcs7.PKCS7Options.NoAttributes,
            ],
        )
    )
    return manifest_mf, cert_sf, cert_rsa


def build_aligned_zip_sections(ordered_files):
    local_part = bytearray()
    central_dir = bytearray()
    count = 0
    dos_time = 0x0000
    dos_date = 0x0021 # 1980-01-01

    for fname, raw_bytes, compress in ordered_files:
        fname_bytes = fname.encode('utf-8')
        crc = zlib.crc32(raw_bytes) & 0xFFFFFFFF
        uncomp_size = len(raw_bytes)

        if compress:
            comp_obj = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
            comp_bytes = comp_obj.compress(raw_bytes) + comp_obj.flush()
            method = 8
        else:
            comp_bytes = raw_bytes
            method = 0

        comp_size = len(comp_bytes)
        local_header_off = len(local_part)

        extra_len = 0
        if not compress:
            data_start = local_header_off + 30 + len(fname_bytes)
            rem = data_start % 4
            if rem != 0:
                extra_len = 4 - rem
        extra_bytes = b'\x00' * extra_len

        lfh = struct.pack('<IHHHHHIIIHH',
            0x04034b50,
            20,
            0,
            method,
            dos_time, dos_date,
            crc,
            comp_size,
            uncomp_size,
            len(fname_bytes),
            extra_len
        )
        local_part.extend(lfh)
        local_part.extend(fname_bytes)
        local_part.extend(extra_bytes)
        local_part.extend(comp_bytes)

        cdfh = struct.pack('<IHHHHHHIIIHHHHHII',
            0x02014b50,
            20,
            20,
            0,
            method,
            dos_time, dos_date,
            crc,
            comp_size,
            uncomp_size,
            len(fname_bytes),
            0,
            0,
            0,
            0,
            0,
            local_header_off
        )
        central_dir.extend(cdfh)
        central_dir.extend(fname_bytes)
        count += 1

    cd_offset = len(local_part)
    cd_size = len(central_dir)
    eocd = struct.pack('<IHHHHIIH',
        0x06054b50,
        0, 0,
        count, count,
        cd_size,
        cd_offset,
        0
    )
    return bytes(local_part), bytes(central_dir), bytes(eocd), count


def compute_apk_v2_digest(section1, section2, section3):
    CHUNK_SIZE = 1048576
    chunk_digests = []
    for sec in (section1, section2, section3):
        offset = 0
        n = len(sec)
        while offset < n:
            chunk = sec[offset:offset + CHUNK_SIZE]
            h = hashlib.sha256()
            h.update(b'\xa5')
            h.update(struct.pack('<I', len(chunk)))
            h.update(chunk)
            chunk_digests.append(h.digest())
            offset += CHUNK_SIZE

    top = hashlib.sha256()
    top.update(b'\x5a')
    top.update(struct.pack('<I', len(chunk_digests)))
    for d in chunk_digests:
        top.update(d)
    return top.digest()


def lp_bytes(b):
    return struct.pack('<I', len(b)) + b


def build_apk_v2_signing_block(local_part, central_dir, eocd, key, cert):
    eocd_for_digest = eocd[:16] + struct.pack('<I', len(local_part)) + eocd[20:]
    top_digest = compute_apk_v2_digest(local_part, central_dir, eocd_for_digest)

    ALGO_ID = 0x0103
    digest_entry = lp_bytes(struct.pack('<I', ALGO_ID) + lp_bytes(top_digest))
    digests_seq  = lp_bytes(digest_entry)

    cert_der  = cert.public_bytes(serialization.Encoding.DER)
    certs_seq = lp_bytes(lp_bytes(cert_der))

    additional_attrs = lp_bytes(b'')
    signed_data = digests_seq + certs_seq + additional_attrs

    signature_bytes = key.sign(signed_data, padding.PKCS1v15(), hashes.SHA256())
    sig_entry = lp_bytes(struct.pack('<I', ALGO_ID) + lp_bytes(signature_bytes))
    sigs_seq  = lp_bytes(sig_entry)

    pub_key_spki = key.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo
    )

    signer = lp_bytes(lp_bytes(signed_data) + sigs_seq + lp_bytes(pub_key_spki))
    signers_seq = lp_bytes(signer)

    pair_payload = struct.pack('<I', 0x7109871a) + signers_seq
    id_val_pair  = struct.pack('<Q', len(pair_payload)) + pair_payload

    rem = (8 + len(id_val_pair) + 8 + 16) % 4096
    if rem != 0:
        pad_needed = 4096 - rem
        if pad_needed < 12:
            pad_needed += 4096
        dummy_val = b'\x00' * (pad_needed - 12)
        dummy_pair_payload = struct.pack('<I', 0x42726577) + dummy_val
        id_val_pair += struct.pack('<Q', len(dummy_pair_payload)) + dummy_pair_payload

    size_of_block = len(id_val_pair) + 8 + 16
    signing_block = (
        struct.pack('<Q', size_of_block)
        + id_val_pair
        + struct.pack('<Q', size_of_block)
        + b'APK Sig Block 42'
    )
    return signing_block


def create_joyboy_apk(output_apk_path):
    manifest_bytes = build_android_manifest()
    arsc_bytes     = build_resources_arsc()
    dex_bytes      = build_classes_dex()

    with open('assets/icon_192.png', 'rb') as f:
        icon_bytes = f.read()
    with open('src/web/index.html', 'rb') as f:
        html_bytes = f.read()

    payload_entries = {
        "resources.arsc":        arsc_bytes,
        "classes.dex":           dex_bytes,
        "res/drawable/icon.png": icon_bytes,
        "AndroidManifest.xml":   manifest_bytes,
        "assets/index.html":     html_bytes,
    }

    key, cert = generate_signing_key_and_cert()
    manifest_mf, cert_sf, cert_rsa = build_v1_signature_files(payload_entries, key, cert)

    ordered_files = [
        ("resources.arsc",        arsc_bytes,     False),
        ("classes.dex",           dex_bytes,      False),
        ("res/drawable/icon.png", icon_bytes,     False),
        ("AndroidManifest.xml",   manifest_bytes, True),
        ("assets/index.html",     html_bytes,     True),
        ("META-INF/MANIFEST.MF",  manifest_mf,    True),
        ("META-INF/CERT.SF",      cert_sf,        True),
        ("META-INF/CERT.RSA",     cert_rsa,       True),
    ]

    local_part, central_dir, eocd, count = build_aligned_zip_sections(ordered_files)
    v2_block = build_apk_v2_signing_block(local_part, central_dir, eocd, key, cert)

    new_cd_offset = len(local_part) + len(v2_block)
    final_eocd = eocd[:16] + struct.pack('<I', new_cd_offset) + eocd[20:]

    final_apk = local_part + v2_block + central_dir + final_eocd
    with open(output_apk_path, 'wb') as f:
        f.write(final_apk)

    print(f"Successfully built signed APK: {output_apk_path} ({len(final_apk)} bytes)")


if __name__ == '__main__':
    create_joyboy_apk('DailyRoutineManager.apk')
