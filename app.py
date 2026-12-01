import datetime
import io
import html
import json
import os
import urllib.parse
from typing import Dict, List, Tuple

import pandas as pd
from PIL import Image, ImageDraw, ImageFont
import streamlit as st
import streamlit.components.v1 as components

try:
    import gspread
    from google.oauth2.service_account import Credentials
    GSPREAD_AVAILABLE = True
except ImportError:
    GSPREAD_AVAILABLE = False


# ==========================================
# 1. 頁面設定與手機優先響應式 CSS
# ==========================================
st.set_page_config(
    page_title="服事與活動報名中心",
    page_icon="📋",
    layout="centered",
)

st.markdown(
    """
    <style>
    /* 手機版面優化：減少左右留白、加大可點擊區域 */
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 3rem;
        padding-left: 0.9rem;
        padding-right: 0.9rem;
        max-width: 720px;
    }
    .lobby-card {
        border: 1px solid #E2D5B5;
        background: linear-gradient(180deg, #FFFDF8 0%, #FAF3E3 100%);
        border-radius: 14px;
        padding: 16px;
        margin-bottom: 10px;
        box-shadow: 0 2px 6px rgba(0,0,0,0.03);
    }
    .lobby-title {
        font-size: 1.18rem;
        font-weight: 800;
        color: #2B2623;
        margin-bottom: 4px;
    }
    .lobby-sub {
        font-size: 0.92rem;
        color: #5E5650;
        margin-bottom: 8px;
    }
    .event-card {
        border: 1px solid #E6DEC8;
        background-color: #FFFDF7;
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 8px;
    }
    .event-card-cancelled {
        border: 1px solid #E5B8B7;
        background-color: #FDF3F2;
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 8px;
    }
    .event-title {
        font-size: 1.04rem;
        font-weight: 700;
        color: #2B2623;
        margin-bottom: 4px;
    }
    .badge-tag {
        display: inline-block;
        background-color: #F3E5AB;
        color: #6B4E00;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 999px;
        margin-left: 6px;
        vertical-align: middle;
    }
    .badge-cancel {
        display: inline-block;
        background-color: #D9534F;
        color: #FFFFFF;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 999px;
        margin-left: 6px;
        vertical-align: middle;
    }
    .event-note {
        font-size: 0.88rem;
        color: #6E655F;
        margin-bottom: 4px;
    }
    .status-banner {
        background-color: #F2F7F1;
        border-left: 4px solid #4A7C59;
        padding: 10px 12px;
        border-radius: 6px;
        margin: 10px 0 14px 0;
        font-size: 0.93rem;
        color: #233D2B;
    }
    div.stButton > button {
        border-radius: 10px;
        min-height: 2.6rem;
        font-weight: 600;
    }
    div.stButton > button[kind="primary"] {
        width: 100%;
        min-height: 3rem;
        font-weight: 700;
        font-size: 1.02rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# 2. 資料結構與預設愛餐試用資料
# ==========================================
LOCAL_DB_FILE = "local_db.json"
SINGLE_TAB_NAME = "服事報名系統"
SINGLE_TAB_HEADERS = [
    "type", "form_id", "key_id", "col1", "col2", "col3", "col4", "col5", "col6", "updated_at"
]

DEFAULT_DB = {
    "forms": [
        {
            "form_id": "2027-MARTHA-MEAL",
            "title": "2027年馬大班愛餐服事",
            "subtitle": "每月第三週為主，依教會年度事工表排定；若臨時有事可隨時回來修改或取消。",
            "default_roles": "廚師:1, 備菜:2, 配菜:2, 善後:2",
            "collapse_half_year": True,
            "visibility": "PUBLIC",   # PUBLIC 或 INVITE_CODE
            "invite_code": "",
            "custom_fields": [],      # 未來可加：[{"name": "需要便當", "type": "checkbox", "options": ""}]
            "active": True,
            "sort_order": 1,
        }
    ],
    "events": [
        {
            "id": "EVT-01",
            "form_id": "2027-MARTHA-MEAL",
            "date": "2027-01-17",
            "name": "一般愛宴",
            "badge": "",
            "note": "約 40 人份，請於 10:00 前抵達廚房備料。",
            "roles_quota": "廚師:1, 備菜:2, 配菜:2, 善後:2",
            "status": "OPEN",  # OPEN(開放報名), CANCELLED(暫停/取消此場), HIDDEN(隱藏)
        },
        {
            "id": "EVT-02",
            "form_id": "2027-MARTHA-MEAL",
            "date": "2027-03-21",
            "name": "春季和會愛宴",
            "badge": "和會",
            "note": "和會人數較多，需加量備餐與餐具整理。",
            "roles_quota": "廚師:2, 備菜:3, 配菜:3, 善後:3",
            "status": "OPEN",
        },
        {
            "id": "EVT-03",
            "form_id": "2027-MARTHA-MEAL",
            "date": "2027-05-16",
            "name": "一般愛宴",
            "badge": "",
            "note": "約 40 人份。",
            "roles_quota": "廚師:1, 備菜:2, 配菜:2, 善後:2",
            "status": "OPEN",
        },
        {
            "id": "EVT-04",
            "form_id": "2027-MARTHA-MEAL",
            "date": "2027-09-19",
            "name": "一般愛宴",
            "badge": "",
            "note": "約 45 人份。",
            "roles_quota": "廚師:1, 備菜:2, 配菜:2, 善後:2",
            "status": "OPEN",
        },
        {
            "id": "EVT-05",
            "form_id": "2027-MARTHA-MEAL",
            "date": "2027-12-19",
            "name": "聖誕感恩聚餐",
            "badge": "聖誕聚餐",
            "note": "年度重要聚會，需提前一小時備料，善後人力需求較高。",
            "roles_quota": "廚師:2, 備菜:3, 配菜:3, 善後:4",
            "status": "OPEN",
        },
    ],
    "records": [],
    "audit_logs": [],
}


def parse_roles_quota(quota_str: str) -> List[Tuple[str, int]]:
    result = []
    if not quota_str:
        return result
    for part in str(quota_str).replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        sep = ":" if ":" in part else ("：" if "：" in part else None)
        if sep:
            role, cap = part.split(sep, 1)
            role = role.strip()
            try:
                cap_int = max(1, int(cap.strip()))
            except ValueError:
                cap_int = 1
            if role:
                result.append((role, cap_int))
        else:
            result.append((part, 1))
    return result


def format_date_with_weekday(date_str: str) -> str:
    weekdays = ["一", "二", "三", "四", "五", "六", "日"]
    try:
        dt = datetime.date.fromisoformat(str(date_str).strip())
        return f"{dt.strftime('%Y/%m/%d')}（{weekdays[dt.weekday()]}）"
    except Exception:
        return str(date_str)


def get_month_num(date_str: str) -> int:
    try:
        return datetime.date.fromisoformat(str(date_str).strip()).month
    except Exception:
        return 1


def get_third_sundays(year: int) -> List[str]:
    """計算指定年份每個月第三個星期日，供後台對照事工表參考"""
    sundays = []
    for month in range(1, 13):
        first_day = datetime.date(year, month, 1)
        # weekday(): Monday=0 ... Sunday=6
        days_until_sun = (6 - first_day.weekday()) % 7
        first_sun = first_day + datetime.timedelta(days=days_until_sun)
        third_sun = first_sun + datetime.timedelta(days=14)
        sundays.append(third_sun.isoformat())
    return sundays


# ==========================================
# 3. 儲存層（單一 Google Sheets 分頁 + 快取 + 本機 fallback）
# ==========================================
def has_gsheets_secrets() -> bool:
    try:
        return (
            GSPREAD_AVAILABLE
            and "gcp_service_account" in st.secrets
            and "connections" in st.secrets
            and "gsheets" in st.secrets["connections"]
            and bool(st.secrets["connections"]["gsheets"].get("spreadsheet_id"))
        )
    except Exception:
        return False


def get_gspread_client():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]), scopes=scopes
    )
    return gspread.authorize(creds)


def _get_or_create_ws(sh, title: str, headers: List[str]):
    try:
        ws = sh.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=500, cols=len(headers))
        ws.append_row(headers)
    existing = ws.get_all_values()
    if not existing:
        ws.append_row(headers)
    return ws


def _load_local_db() -> dict:
    if not os.path.exists(LOCAL_DB_FILE):
        with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_DB, f, ensure_ascii=False, indent=2)
        return json.loads(json.dumps(DEFAULT_DB))
    with open(LOCAL_DB_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    for k, v in DEFAULT_DB.items():
        if k not in data:
            data[k] = json.loads(json.dumps(v))
    return data


def _save_local_db(data: dict) -> None:
    with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@st.cache_data(ttl=120, show_spinner=False)
def _cached_load_gsheets(spreadsheet_id: str, _cache_bust: int) -> dict:
    """一次讀取單一 Google Sheets 分頁並解析為結構化資料"""
    gc = get_gspread_client()
    sh = gc.open_by_key(spreadsheet_id)
    ws = _get_or_create_ws(sh, SINGLE_TAB_NAME, SINGLE_TAB_HEADERS)
    rows = ws.get_all_records()

    if not rows:
        return json.loads(json.dumps(DEFAULT_DB))

    forms = []
    events = []
    records = []
    audit_logs = []

    for r in rows:
        rtype = str(r.get("type", "")).strip().upper()
        fid = str(r.get("form_id", "")).strip()
        kid = str(r.get("key_id", "")).strip()

        if rtype == "FORM":
            try:
                meta = json.loads(str(r.get("col4") or "{}"))
            except Exception:
                meta = {}
            forms.append(
                {
                    "form_id": fid or f"FORM-{len(forms)+1}",
                    "title": str(r.get("col1") or "未命名活動"),
                    "subtitle": str(r.get("col2") or ""),
                    "default_roles": str(r.get("col3") or "廚師:1, 備菜:2, 配菜:2, 善後:2"),
                    "collapse_half_year": bool(meta.get("collapse_half_year", True)),
                    "visibility": str(meta.get("visibility", "PUBLIC")),
                    "invite_code": str(meta.get("invite_code", "")),
                    "custom_fields": meta.get("custom_fields", []),
                    "active": str(r.get("col5", "True")).lower() in ("true", "1", "yes", "是"),
                    "sort_order": int(r.get("col6") or (len(forms) + 1)),
                }
            )
        elif rtype == "EVENT":
            events.append(
                {
                    "id": kid or f"EVT-{len(events)+1:02d}",
                    "form_id": fid,
                    "date": str(r.get("col1") or ""),
                    "name": str(r.get("col2") or ""),
                    "badge": str(r.get("col3") or ""),
                    "note": str(r.get("col4") or ""),
                    "roles_quota": str(r.get("col5") or ""),
                    "status": str(r.get("col6") or "OPEN").upper(),
                }
            )
        elif rtype == "RECORD":
            try:
                extra_answers = json.loads(str(r.get("col6") or "{}"))
            except Exception:
                extra_answers = {}
            records.append(
                {
                    "form_id": fid,
                    "event_id": kid,
                    "date": str(r.get("col1") or ""),
                    "event_name": str(r.get("col2") or ""),
                    "role": str(r.get("col3") or ""),
                    "member_name": str(r.get("col4") or ""),
                    "note": str(r.get("col5") or ""),
                    "custom_answers": extra_answers,
                    "updated_at": str(r.get("updated_at") or ""),
                }
            )
        elif rtype == "LOG":
            audit_logs.append(
                {
                    "form_id": fid,
                    "member_name": kid,
                    "action": str(r.get("col1") or ""),
                    "detail": str(r.get("col2") or ""),
                    "timestamp": str(r.get("updated_at") or ""),
                }
            )

    if not forms:
        forms = json.loads(json.dumps(DEFAULT_DB["forms"]))

    return {
        "forms": forms,
        "events": events,
        "records": records,
        "audit_logs": audit_logs,
    }


def _sync_to_gsheets(spreadsheet_id: str, db: dict) -> None:
    """單次批次覆寫該分頁，降低網路往返延遲"""
    gc = get_gspread_client()
    sh = gc.open_by_key(spreadsheet_id)
    ws = _get_or_create_ws(sh, SINGLE_TAB_NAME, SINGLE_TAB_HEADERS)

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    values = [SINGLE_TAB_HEADERS]

    for fm in db["forms"]:
        meta_json = json.dumps(
            {
                "collapse_half_year": bool(fm.get("collapse_half_year", True)),
                "visibility": fm.get("visibility", "PUBLIC"),
                "invite_code": fm.get("invite_code", ""),
                "custom_fields": fm.get("custom_fields", []),
            },
            ensure_ascii=False,
        )
        values.append(
            [
                "FORM",
                fm.get("form_id", ""),
                "MAIN",
                fm.get("title", ""),
                fm.get("subtitle", ""),
                fm.get("default_roles", ""),
                meta_json,
                str(fm.get("active", True)),
                str(fm.get("sort_order", 1)),
                now_str,
            ]
        )

    for ev in db["events"]:
        values.append(
            [
                "EVENT",
                ev.get("form_id", ""),
                ev.get("id", ""),
                ev.get("date", ""),
                ev.get("name", ""),
                ev.get("badge", ""),
                ev.get("note", ""),
                ev.get("roles_quota", ""),
                ev.get("status", "OPEN"),
                "",
            ]
        )

    for r in db["records"]:
        ans_json = json.dumps(r.get("custom_answers", {}), ensure_ascii=False)
        values.append(
            [
                "RECORD",
                r.get("form_id", ""),
                r.get("event_id", ""),
                r.get("date", ""),
                r.get("event_name", ""),
                r.get("role", ""),
                r.get("member_name", ""),
                r.get("note", ""),
                ans_json,
                r.get("updated_at", ""),
            ]
        )

    for lg in db["audit_logs"][-400:]:
        values.append(
            [
                "LOG",
                lg.get("form_id", ""),
                lg.get("member_name", ""),
                lg.get("action", ""),
                lg.get("detail", ""),
                "",
                "",
                "",
                "",
                lg.get("timestamp", ""),
            ]
        )

    ws.clear()
    ws.update(range_name="A1", values=values)


def init_session_db(force_reload: bool = False) -> None:
    if "cache_bust" not in st.session_state:
        st.session_state.cache_bust = 0
    if force_reload:
        st.session_state.cache_bust += 1
        _cached_load_gsheets.clear()

    if "db" not in st.session_state or force_reload:
        if has_gsheets_secrets():
            sid = st.secrets["connections"]["gsheets"]["spreadsheet_id"]
            st.session_state.db = _cached_load_gsheets(sid, st.session_state.cache_bust)
            st.session_state.storage_mode = f"Google Sheets（{SINGLE_TAB_NAME}）"
        else:
            st.session_state.db = _load_local_db()
            st.session_state.storage_mode = "本機試用模式（尚未連結 Google Sheets）"


def persist_db() -> None:
    db = st.session_state.db
    _save_local_db(db)
    if has_gsheets_secrets():
        sid = st.secrets["connections"]["gsheets"]["spreadsheet_id"]
        _sync_to_gsheets(sid, db)
        st.session_state.cache_bust += 1
        _cached_load_gsheets.clear()
        _cached_load_gsheets(sid, st.session_state.cache_bust)


init_session_db()


# ==========================================
# 4. 服事總表建構與匯出（Excel / PNG 圖片）
# ==========================================
def build_summary_dataframe(form_obj: dict, db: dict) -> pd.DataFrame:
    fid = form_obj["form_id"]
    events = sorted(
        [e for e in db["events"] if e.get("form_id") == fid and e.get("status") != "HIDDEN"],
        key=lambda x: str(x.get("date", "")),
    )
    records = [r for r in db["records"] if r.get("form_id") == fid]

    all_roles = []
    for ev in events:
        for role, _ in parse_roles_quota(ev.get("roles_quota", "")):
            if role not in all_roles:
                all_roles.append(role)
    if not all_roles:
        all_roles = [r for r, _ in parse_roles_quota(form_obj.get("default_roles", ""))]

    rows = []
    for ev in events:
        eid = ev.get("id")
        status_prefix = "【已取消】" if ev.get("status") == "CANCELLED" else ""
        ev_label = f"{status_prefix}{format_date_with_weekday(ev.get('date', ''))} {ev.get('name', '')}"
        if ev.get("badge"):
            ev_label += f" [{ev['badge']}]"
        row_dict = {"場次": ev_label}

        for role in all_roles:
            matched = []
            for r in records:
                if r.get("event_id") == eid and r.get("role") == role:
                    m_name = str(r.get("member_name", "")).strip()
                    m_note = str(r.get("note", "")).strip()
                    matched.append(f"{m_name}（{m_note}）" if m_note else m_name)
            row_dict[role] = "、".join(matched) if matched else "—"
        rows.append(row_dict)

    return pd.DataFrame(rows)


def export_excel_bytes(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="服事總表")
        ws = writer.sheets["服事總表"]
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len * 2 + 4, 14), 48)
    buf.seek(0)
    return buf.getvalue()


def export_png_bytes(df: pd.DataFrame, title: str, subtitle: str) -> bytes:
    if df.empty:
        img = Image.new("RGB", (880, 200), "#FFFDF7")
        draw = ImageDraw.Draw(img)
        draw.text((30, 80), f"{title} — 尚無場次資料", fill="#333333")
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()

    cols = list(df.columns)
    n_rows = len(df)
    col_widths = []
    for c in cols:
        max_chars = max([len(str(c))] + [len(str(v)) for v in df[c]])
        col_widths.append(max(135, min(max_chars * 18 + 34, 350)))

    margin_x, margin_y, header_h, row_h = 28, 26, 80, 52
    total_w = margin_x * 2 + sum(col_widths)
    total_h = margin_y * 2 + header_h + 44 + row_h * n_rows

    img = Image.new("RGB", (total_w, total_h), "#FFFDF7")
    draw = ImageDraw.Draw(img)

    font_paths = [
        "NotoSansTC-Bold.ttf",
        "NotoSansTC-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "C:/Windows/Fonts/msjh.ttc",
    ]
    font_title = ImageFont.load_default()
    font_sub = ImageFont.load_default()
    font_body = ImageFont.load_default()
    for fp in font_paths:
        if os.path.exists(fp):
            try:
                font_title = ImageFont.truetype(fp, 26)
                font_sub = ImageFont.truetype(fp, 16)
                font_body = ImageFont.truetype(fp, 16)
                break
            except Exception:
                pass

    draw.text((margin_x, margin_y), title, fill="#2B2623", font=font_title)
    if subtitle:
        draw.text((margin_x, margin_y + 36), subtitle[:65], fill="#6E655F", font=font_sub)

    table_top = margin_y + header_h
    x = margin_x
    for idx, c in enumerate(cols):
        w = col_widths[idx]
        draw.rectangle([x, table_top, x + w, table_top + 44], fill="#EFE6CE", outline="#D6C7A5")
        draw.text((x + 10, table_top + 11), str(c), fill="#2B2623", font=font_body)
        x += w

    for r_idx, (_, r_data) in enumerate(df.iterrows()):
        y = table_top + 44 + r_idx * row_h
        bg = "#FFFFFF" if r_idx % 2 == 0 else "#FAF6EC"
        x = margin_x
        for c_idx, c in enumerate(cols):
            w = col_widths[c_idx]
            draw.rectangle([x, y, x + w, y + row_h], fill=bg, outline="#E5DBC3")
            val_text = str(r_data[c])
            if len(val_text) > 25:
                val_text = val_text[:24] + "…"
            draw.text((x + 10, y + 14), val_text, fill="#2B2623", font=font_body)
            x += w

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _load_invite_font(size: int, bold: bool = False):
    candidates = []
    if bold:
        candidates += [
            "NotoSansTC-Bold.ttf",
            "NotoSansTC-Regular.ttf",
            "C:/Windows/Fonts/msjhbd.ttc",
            "C:/Windows/Fonts/msjh.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/System/Library/Fonts/PingFang.ttc",
        ]
    else:
        candidates += [
            "NotoSansTC-Regular.ttf",
            "C:/Windows/Fonts/msjh.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/System/Library/Fonts/PingFang.ttc",
        ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _wrap_invite_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> List[str]:
    if not text:
        return []
    out_lines: List[str] = []
    for para in str(text).splitlines():
        if not para.strip():
            out_lines.append("")
            continue
        cur = ""
        for ch in para:
            test = cur + ch
            bbox = draw.textbbox((0, 0), test, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                cur = test
            else:
                if cur:
                    out_lines.append(cur)
                cur = ch
        if cur:
            out_lines.append(cur)
    return out_lines


def generate_event_invite_card(
    title: str,
    subtitle: str,
    roles_quota: str,
    visibility_label: str = "公開顯示",
    app_url: str = "",
    qr_bytes=None,
) -> bytes:
    # 保留 qr_bytes 參數，日後若需加上 QR Code 可無縫接軌
    width, height = 1080, 1350
    bg_color = (247, 245, 238)
    header_bg = (31, 78, 61)
    card_bg = (255, 255, 255)
    accent_color = (217, 72, 62)
    text_dark = (30, 35, 33)
    text_muted = (105, 112, 108)

    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    font_tag = _load_invite_font(26, bold=True)
    font_title = _load_invite_font(50, bold=True)
    font_meta = _load_invite_font(28, bold=False)
    font_sec = _load_invite_font(32, bold=True)
    font_body = _load_invite_font(28, bold=False)
    font_cta = _load_invite_font(32, bold=True)
    font_url = _load_invite_font(22, bold=False)

    draw.rectangle([0, 0, width, 265], fill=header_bg)
    draw.text((64, 42), "活動與服事邀請卡", fill=(180, 230, 205), font=font_tag)

    t_lines = _wrap_invite_text(draw, title or "服事活動", font_title, width - 128)[:2]
    ty = 88
    for tl in t_lines:
        draw.text((64, ty), tl, fill=(255, 255, 255), font=font_title)
        ty += 58

    draw.text((64, 212), f"可見性：{visibility_label}", fill=(245, 235, 190), font=font_meta)

    draw.rounded_rectangle([64, 298, width - 64, 560], radius=24, fill=card_bg)
    draw.text((96, 324), "活動說明", fill=header_bg, font=font_sec)
    sub_text = (subtitle or "").strip() or "歡迎弟兄姊妹一同參與服事，可隨時至線上表單填寫或調整。"
    sub_lines = _wrap_invite_text(draw, sub_text, font_body, width - 192)[:4]
    sy = 374
    for sl in sub_lines:
        draw.text((96, sy), sl, fill=text_dark, font=font_body)
        sy += 42

    draw.rounded_rectangle([64, 592, width - 64, 1044], radius=24, fill=card_bg)
    draw.text((96, 618), "預設項目與名額", fill=header_bg, font=font_sec)
    raw_rq = str(roles_quota or "").replace("，", ",").replace("\n", ",")
    rq_items = [p.strip() for p in raw_rq.split(",") if p.strip()]
    ry = 674
    if not rq_items:
        draw.text((96, ry), "• 依各場次設定開放報名", fill=text_muted, font=font_body)
    else:
        for item in rq_items[:6]:
            for wl in _wrap_invite_text(draw, f"• {item}", font_body, width - 192)[:1]:
                draw.text((96, ry), wl, fill=text_dark, font=font_body)
                ry += 52
        if len(rq_items) > 6:
            draw.text(
                (96, ry),
                f"……另有 {len(rq_items) - 6} 項，詳見報名表單",
                fill=text_muted,
                font=font_body,
            )

    draw.rounded_rectangle([64, 1076, width - 64, 1254], radius=24, fill=accent_color)
    draw.text((96, 1110), "👉 前往線上報名系統填寫 / 修改", fill=(255, 255, 255), font=font_cta)
    clean_url = (app_url or "").strip()
    if clean_url:
        for ul in _wrap_invite_text(draw, clean_url, font_url, width - 192)[:1]:
            draw.text((96, 1168), ul, fill=(255, 235, 235), font=font_url)
    else:
        draw.text(
            (96, 1168),
            "開啟報名系統連結即可選擇場次與項目",
            fill=(255, 235, 235),
            font=font_url,
        )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def get_configured_app_url() -> str:
    try:
        return str(st.secrets.get("app_url", "")).strip().rstrip("/")
    except Exception:
        return ""


def build_event_card_url(base_url: str, form_id: str, invite_code: str = "") -> str:
    clean_base = str(base_url or "").strip().rstrip("/")
    fid_enc = urllib.parse.quote(str(form_id or "").strip())
    query = f"?form={fid_enc}"
    if str(invite_code or "").strip():
        query += f"&invite={urllib.parse.quote(str(invite_code).strip())}"
    return f"{clean_base}/{query}" if clean_base else query


def render_invite_card_and_link_panel(
    card_bytes: bytes,
    title: str,
    form_id: str,
    invite_code: str = "",
    state_prefix: str = "card_panel",
) -> None:
    clean_title = (title or "活動報名").strip()
    st.image(
        card_bytes,
        caption=f"{clean_title} - 邀請卡",
        use_container_width=True,
    )
    st.download_button(
        label="⬇️ 下載活動邀請卡（PNG）",
        data=card_bytes,
        file_name=f"{clean_title}_邀請卡.png",
        mime="image/png",
        key=f"{state_prefix}_dl_png",
    )

    st.markdown("#### 🔗 活動卡片超連結")
    default_base = get_configured_app_url()
    custom_base = default_base
    if not custom_base:
        st.warning("請管理者在 Streamlit Secrets 設定 app_url。")
        return
    card_url = build_event_card_url(custom_base, form_id, invite_code)
    if custom_base:
        st.markdown(f"**活動卡片超連結：** [{clean_title}]({card_url})")
        st.code(f"[{clean_title}]({card_url})", language="markdown")
    else:
        st.info(f"填入系統網址後，將自動產生「{clean_title}」專屬的活動卡片超連結（目前參數：{card_url}）。")


    if not st.session_state.get("admin_unlocked", False):
        return
    st.markdown("#### 💬 LINE 互動卡片分享")
    try:
        default_liff = str(st.secrets.get("line_liff_id", "")).strip()
    except Exception:
        default_liff = ""
    liff_id = default_liff
    # Use current saved activity data rather than stale generated PNG metadata.
    current = next((f for f in st.session_state.db.get("forms", []) if f.get("form_id") == form_id), None)
    if not current or not current.get("active", True):
        st.warning("活動已停用或不存在，無法分享。")
        return
    import re
    try:
        parsed = urllib.parse.urlsplit(custom_base)
        valid_base = parsed.scheme == "https" and bool(parsed.hostname) and not parsed.query and not parsed.fragment and not parsed.username and not parsed.password
    except ValueError:
        valid_base = False
    if not valid_base or not re.fullmatch(r"[0-9]+-[A-Za-z0-9_-]+", liff_id):
        st.info("請管理者檢查 Secrets 的 app_url 與 line_liff_id 設定。")
        return
    # Never include an invitation code in the public sharing service URL.
    public_url = build_event_card_url(custom_base, form_id)
    subtitle = str(current.get("subtitle") or "活動報名").strip() or "活動報名"
    description = "歡迎弟兄姊妹一起參與，請點選下方按鈕查看場次及報名項目。"
    if current.get("visibility") == "INVITE_CODE":
        description += " 本活動需輸入邀請碼。"
        st.caption("邀請碼不會放入 LINE 分享網址，請另行提供給受邀者。")
    params = urllib.parse.urlencode({"mode":"service", "title":str(current.get("title") or clean_title)[:120], "sub":subtitle[:120], "desc":description, "url":public_url, "btn":"立即報名"})
    share_url = f"https://liff.line.me/{liff_id}?{params}"
    safe_url = html.escape(share_url, quote=True)
    st.markdown(
        f'<a href="{safe_url}" target="_self" style="display:block;background:#06a84e;'
        'color:white;text-align:center;padding:14px;border-radius:10px;'
        'font-weight:700;text-decoration:none;">分享到 LINE 群組（直接開啟）</a>',
        unsafe_allow_html=True,
    )
    with st.expander("若無法直接開啟／電腦分享備用方式"):
        st.link_button("在新視窗開啟 LINE 分享", share_url)
        st.caption("也可使用下方複製圖示，將網址傳到自己的 LINE，再從手機 LINE 點開。")
        st.code(share_url, language=None)




# ==========================================
# 5. 頂部導覽與分頁架構
# ==========================================
db = st.session_state.db

# 支援網址參數直達指定活動（例如 ?form=2027-MARTHA-MEAL&invite=XXX）
qp = st.query_params
if "active_form_id" not in st.session_state:
    st.session_state.active_form_id = qp.get("form", None)
if "entered_invite_code" not in st.session_state:
    st.session_state.entered_invite_code = qp.get("invite", "")

top_c1, top_c2 = st.columns([3, 1])
with top_c1:
    st.caption(f"連線狀態：{st.session_state.storage_mode}")
with top_c2:
    if st.button("🔄 同步最新"):
        init_session_db(force_reload=True)
        st.rerun()

# ==========================================
# 第一／二層：前台（首頁活動方塊牆 -> 單一活動報名表單）
# ==========================================
tab_front, tab_admin = st.tabs(["🏠 活動與服事報名", "⚙️ 後台管理"])
with tab_front:
    active_forms = sorted(
        [f for f in db["forms"] if f.get("active", True)],
        key=lambda x: int(x.get("sort_order", 1)),
    )
    form_map = {f["form_id"]: f for f in active_forms}

    # 若指定 form_id 不存在或已下架，回到首頁方塊牆
    if st.session_state.active_form_id and st.session_state.active_form_id not in form_map:
        st.session_state.active_form_id = None

    # ------------------------------------------
    # 第一層：首頁活動方塊牆
    # ------------------------------------------
    if st.session_state.active_form_id is None:
        st.markdown("## 教會服事與活動報名中心")
        st.caption("請點選下方要報名的活動卡片進入填寫：")

        # 邀請碼解鎖區（僅在後台有設定「邀請碼限定活動」時才顯示）
        has_private_forms = any(f.get("visibility") == "INVITE_CODE" for f in active_forms)
        if has_private_forms:
            with st.expander("🔑 有專屬活動邀請碼？點此輸入解鎖"):
                code_in = st.text_input(
                    "輸入邀請碼",
                    value=st.session_state.entered_invite_code,
                    placeholder="請輸入收到的邀請碼",
                ).strip()
                if code_in != st.session_state.entered_invite_code:
                    st.session_state.entered_invite_code = code_in
                    st.rerun()

        visible_forms = []
        for fm in active_forms:
            if fm.get("visibility", "PUBLIC") == "PUBLIC":
                visible_forms.append(fm)
            else:
                req_code = str(fm.get("invite_code", "")).strip()
                if req_code and st.session_state.entered_invite_code.lower() == req_code.lower():
                    visible_forms.append(fm)

        if not visible_forms:
            st.info("目前尚未有公開開放的活動卡片。")
        else:
            for fm in visible_forms:
                fid = fm["form_id"]
                ev_count = sum(
                    1 for e in db["events"]
                    if e.get("form_id") == fid and e.get("status") == "OPEN"
                )
                lock_badge = (
                    "<span class='badge-tag'>受邀專屬</span>"
                    if fm.get("visibility") == "INVITE_CODE"
                    else ""
                )
                st.markdown(
                    f"""
                    <div class='lobby-card'>
                        <div class='lobby-title'>{fm.get('title', '')}{lock_badge}</div>
                        <div class='lobby-sub'>{fm.get('subtitle') or '點擊下方按鈕進入報名與查詢'}</div>
                        <div style='font-size:0.85rem; color:#7A6229; font-weight:600;'>
                            🟢 開放報名中 ｜ 共 {ev_count} 個場次
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(f"👉 進入「{fm.get('title', '')}」報名", key=f"enter_{fid}", type="primary"):
                    st.session_state.active_form_id = fid
                    st.rerun()

    # ------------------------------------------
    # 第二層：單一活動報名表單
    # ------------------------------------------
    else:
        current_form = form_map[st.session_state.active_form_id]
        fid = current_form["form_id"]

        if st.button("← 返回活動列表"):
            st.session_state.active_form_id = None
            st.rerun()

        st.markdown(f"## {current_form.get('title', '')}")
        if current_form.get("subtitle"):
            st.markdown(f"<div class='event-note'>{current_form['subtitle']}</div>", unsafe_allow_html=True)

        form_events = sorted(
            [e for e in db["events"] if e.get("form_id") == fid and e.get("status") != "HIDDEN"],
            key=lambda x: str(x.get("date", "")),
        )

        if not form_events:
            st.info("此活動尚未排定任何場次，請洽管理員於「後台管理」新增場次。")
        else:
            # 1. 純自行輸入姓名 + 已報名人員快速點選
            st.markdown("<div id='registration-name-anchor'></div>", unsafe_allow_html=True)
            if st.session_state.pop(f"scroll_to_name_{fid}", False):
                flash_msg = st.session_state.pop(f"flash_msg_{fid}", "")
                flash_type = st.session_state.pop(f"flash_type_{fid}", "success")
                if flash_msg:
                    if flash_type == "warning":
                        st.warning(flash_msg)
                    else:
                        st.success(flash_msg)
                components.html(
                    """
                    <script>
                    setTimeout(function() {
                        const anchor = window.parent.document.getElementById('registration-name-anchor');
                        if (anchor) {
                            anchor.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        }
                    }, 120);
                    </script>
                    """,
                    height=0,
                )
            st.markdown("### 1. 輸入您的姓名")
            existing_names = sorted(
                {
                    str(r.get("member_name", "")).strip()
                    for r in db["records"]
                    if r.get("form_id") == fid and str(r.get("member_name", "")).strip()
                }
            )

            name_input_key = f"user_name_input_{fid}"
            if name_input_key not in st.session_state:
                st.session_state[name_input_key] = ""

            if existing_names:
                st.caption("已報名同工（點一下名字可直接帶入修改或取消）：")
                btn_cols = st.columns(min(4, max(2, len(existing_names))))
                for idx, m_name in enumerate(existing_names):
                    with btn_cols[idx % len(btn_cols)]:
                        if st.button(m_name, key=f"quick_pick_{fid}_{m_name}"):
                            st.session_state[name_input_key] = m_name
                            st.rerun()

            active_user = st.text_input(
                "請輸入姓名（第一次報名請直接輸入；修改請輸入同姓名或點上方按鈕）",
                placeholder="例如：林志豪",
                key=name_input_key,
            ).strip()

            # 讀取該使用者在目前活動的既有紀錄
            user_existing_pairs = set()
            user_existing_notes: Dict[str, str] = {}
            user_existing_custom: Dict[str, dict] = {}
            if active_user:
                for r in db["records"]:
                    if r.get("form_id") == fid and str(r.get("member_name", "")).strip() == active_user:
                        eid = str(r.get("event_id", ""))
                        role = str(r.get("role", ""))
                        user_existing_pairs.add((eid, role))
                        if eid not in user_existing_notes and str(r.get("note", "")).strip():
                            user_existing_notes[eid] = str(r.get("note", "")).strip()
                        if eid not in user_existing_custom and r.get("custom_answers"):
                            user_existing_custom[eid] = r.get("custom_answers", {})

            if active_user:
                matched_evs = [
                    e for e in form_events
                    if any(pair[0] == e["id"] for pair in user_existing_pairs)
                ]
                if matched_evs:
                    summary_txt = "；".join(
                        f"{e['date'][5:]} {e['name']}（{'、'.join(role for (eid, role) in user_existing_pairs if eid == e['id'])}）"
                        for e in matched_evs
                    )
                    st.markdown(
                        f"<div class='status-banner'><b>{active_user}</b> 目前已報名 <b>{len(matched_evs)}</b> 場：{summary_txt}</div>",
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        f"<div class='status-banner'><b>{active_user}</b> 目前尚未報名此活動，請在下方勾選場次與項目。</div>",
                        unsafe_allow_html=True,
                    )

            custom_fields = current_form.get("custom_fields", [])

            def render_event_cards(ev_list: List[dict], grp_key: str):
                for ev in ev_list:
                    eid = ev["id"]
                    is_cancelled = ev.get("status") == "CANCELLED"
                    date_disp = format_date_with_weekday(ev.get("date", ""))
                    badge_html = f"<span class='badge-tag'>{ev['badge']}</span>" if ev.get("badge") else ""
                    cancel_html = "<span class='badge-cancel'>本場次已暫停／取消</span>" if is_cancelled else ""
                    card_cls = "event-card-cancelled" if is_cancelled else "event-card"

                    st.markdown(
                        f"""
                        <div class='{card_cls}'>
                            <div class='event-title'>{date_disp} {ev.get('name', '')}{badge_html}{cancel_html}</div>
                            <div class='event-note'>{ev.get('note') or '依現場需求協助安排'}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    roles_quota = parse_roles_quota(ev.get("roles_quota", ""))
                    cols = st.columns(2)
                    for idx, (role_name, cap) in enumerate(roles_quota):
                        col = cols[idx % 2]
                        role_recs = [
                            r for r in db["records"]
                            if r.get("form_id") == fid and r.get("event_id") == eid and r.get("role") == role_name
                        ]
                        current_names = [
                            str(r.get("member_name", "")).strip()
                            for r in role_recs
                            if str(r.get("member_name", "")).strip()
                        ]
                        is_mine = bool(active_user and active_user in current_names)
                        is_full = len(current_names) >= cap
                        disabled_flag = bool(is_cancelled or (is_full and not is_mine))

                        cb_key = f"cb_{fid}_{grp_key}_{eid}_{role_name}_{active_user or 'guest'}"
                        if cb_key not in st.session_state:
                            st.session_state[cb_key] = is_mine

                        if is_cancelled:
                            suffix = "（已取消）"
                        elif disabled_flag:
                            suffix = "（已滿）"
                        else:
                            suffix = f"（{len(current_names)}/{cap}）"

                        with col:
                            st.checkbox(
                                f"{role_name} {suffix}",
                                disabled=disabled_flag,
                                key=cb_key,
                            )
                            if current_names:
                                st.caption(f"已報：{'、'.join(current_names)}")
                            else:
                                st.caption("尚無人報名")

                    # 渲染後台設定的自訂額外欄位（例如便當、素食、保險個資）
                    if custom_fields and not is_cancelled:
                        prev_ans = user_existing_custom.get(eid, {})
                        for cf_idx, cf in enumerate(custom_fields):
                            cf_name = cf.get("name", f"欄位{cf_idx+1}")
                            cf_type = cf.get("type", "text")
                            cf_key = f"cf_{fid}_{grp_key}_{eid}_{cf_idx}_{active_user or 'guest'}"
                            if cf_type == "checkbox":
                                if cf_key not in st.session_state:
                                    st.session_state[cf_key] = bool(prev_ans.get(cf_name, False))
                                st.checkbox(cf_name, key=cf_key)
                            elif cf_type == "select":
                                opts = [o.strip() for o in str(cf.get("options", "")).split(",") if o.strip()]
                                if not opts:
                                    opts = ["是", "否"]
                                if cf_key not in st.session_state:
                                    default_val = prev_ans.get(cf_name, opts[0])
                                    st.session_state[cf_key] = default_val if default_val in opts else opts[0]
                                st.selectbox(cf_name, options=opts, key=cf_key)
                            else:
                                if cf_key not in st.session_state:
                                    st.session_state[cf_key] = str(prev_ans.get(cf_name, ""))
                                st.text_input(cf_name, key=cf_key)

                    note_key = f"note_{fid}_{grp_key}_{eid}_{active_user or 'guest'}"
                    if note_key not in st.session_state:
                        st.session_state[note_key] = user_existing_notes.get(eid, "")
                    st.text_input(
                        f"{ev.get('name', '')} 個人備註（選填）",
                        placeholder="例如：11:30 需先離開、可帶鍋具",
                        disabled=is_cancelled,
                        key=note_key,
                    )
                    st.divider()

            st.markdown("### 2. 勾選場次與項目")
            if current_form.get("collapse_half_year", True):
                h1_events = [e for e in form_events if get_month_num(e.get("date", "")) <= 6]
                h2_events = [e for e in form_events if get_month_num(e.get("date", "")) > 6]
                if h1_events:
                    with st.expander(f"上半年（1–6月）｜共 {len(h1_events)} 場", expanded=True):
                        render_event_cards(h1_events, "H1")
                if h2_events:
                    with st.expander(f"下半年（7–12月）｜共 {len(h2_events)} 場", expanded=False):
                        render_event_cards(h2_events, "H2")
                groups_for_submit = [("H1", h1_events), ("H2", h2_events)]
            else:
                render_event_cards(form_events, "ALL")
                groups_for_submit = [("ALL", form_events)]

            st.markdown("### 3. 儲存更新")
            if st.button("💾 儲存 / 更新我的報名", type="primary"):
                if not active_user:
                    st.error("請先在上方輸入您的姓名。")
                else:
                    new_selected_map: Dict[Tuple[str, str], dict] = {}
                    for grp_key, grp_evs in groups_for_submit:
                        for ev in grp_evs:
                            if ev.get("status") == "CANCELLED":
                                continue
                            eid = ev["id"]
                            ev_note = str(st.session_state.get(f"note_{fid}_{grp_key}_{eid}_{active_user}", "")).strip()
                            ev_custom = {}
                            for cf_idx, cf in enumerate(custom_fields):
                                cf_name = cf.get("name", f"欄位{cf_idx+1}")
                                cf_key = f"cf_{fid}_{grp_key}_{eid}_{cf_idx}_{active_user}"
                                ev_custom[cf_name] = st.session_state.get(cf_key, "")

                            for role_name, _ in parse_roles_quota(ev.get("roles_quota", "")):
                                cb_key = f"cb_{fid}_{grp_key}_{eid}_{role_name}_{active_user}"
                                if st.session_state.get(cb_key, False):
                                    new_selected_map[(eid, role_name)] = {
                                        "note": ev_note,
                                        "custom_answers": ev_custom,
                                    }

                    event_lookup = {e["id"]: e for e in form_events}
                    old_pairs = {
                        (str(r.get("event_id", "")), str(r.get("role", "")))
                        for r in db["records"]
                        if r.get("form_id") == fid and str(r.get("member_name", "")).strip() == active_user
                    }
                    new_pairs = set(new_selected_map.keys())

                    added_pairs = sorted(new_pairs - old_pairs)
                    removed_pairs = sorted(old_pairs - new_pairs)
                    kept_pairs = sorted(old_pairs & new_pairs)

                    accepted_adds = []
                    rejected_full = []
                    for eid, role_name in added_pairs:
                        ev = event_lookup.get(eid)
                        if not ev or ev.get("status") == "CANCELLED":
                            continue
                        cap = dict(parse_roles_quota(ev.get("roles_quota", ""))).get(role_name, 1)
                        curr_cnt = sum(
                            1 for r in db["records"]
                            if r.get("form_id") == fid and r.get("event_id") == eid and r.get("role") == role_name
                        )
                        if curr_cnt < cap:
                            accepted_adds.append((eid, role_name))
                        else:
                            rejected_full.append(f"{ev.get('date')} {ev.get('name')} - {role_name}")

                    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    updated_records = []
                    for r in db["records"]:
                        if r.get("form_id") == fid and str(r.get("member_name", "")).strip() == active_user:
                            pair = (str(r.get("event_id", "")), str(r.get("role", "")))
                            if pair in removed_pairs:
                                continue
                            if pair in kept_pairs:
                                r_copy = dict(r)
                                r_copy["note"] = new_selected_map[pair]["note"]
                                r_copy["custom_answers"] = new_selected_map[pair]["custom_answers"]
                                r_copy["updated_at"] = now_str
                                updated_records.append(r_copy)
                        else:
                            updated_records.append(r)

                    for eid, role_name in accepted_adds:
                        ev = event_lookup[eid]
                        updated_records.append(
                            {
                                "form_id": fid,
                                "event_id": eid,
                                "date": ev.get("date", ""),
                                "event_name": ev.get("name", ""),
                                "role": role_name,
                                "member_name": active_user,
                                "note": new_selected_map[(eid, role_name)]["note"],
                                "custom_answers": new_selected_map[(eid, role_name)]["custom_answers"],
                                "updated_at": now_str,
                            }
                        )

                    log_parts = []
                    for eid, role_name in accepted_adds:
                        ev = event_lookup[eid]
                        log_parts.append(f"新增 {ev.get('date')} {ev.get('name')}（{role_name}）")
                    for eid, role_name in removed_pairs:
                        ev = event_lookup.get(eid, {})
                        log_parts.append(f"取消 {ev.get('date', eid)} {ev.get('name', '')}（{role_name}）")
                    if not accepted_adds and not removed_pairs and kept_pairs:
                        log_parts.append("更新備註或自訂欄位")

                    if log_parts:
                        db["audit_logs"].append(
                            {
                                "form_id": fid,
                                "member_name": active_user,
                                "action": "更新報名",
                                "detail": "；".join(log_parts),
                                "timestamp": now_str,
                            }
                        )

                    db["records"] = updated_records
                    persist_db()

                    for k in list(st.session_state.keys()):
                        if k.startswith((f"cb_{fid}_", f"note_{fid}_", f"cf_{fid}_")) and k.endswith(f"_{active_user}"):
                            del st.session_state[k]

                    if rejected_full:
                        st.session_state[f"flash_type_{fid}"] = "warning"
                        st.session_state[f"flash_msg_{fid}"] = f"已更新報名，但以下項目剛額滿未能加入：{'、'.join(rejected_full)}"
                    else:
                        st.session_state[f"flash_type_{fid}"] = "success"
                        st.session_state[f"flash_msg_{fid}"] = f"已為 {active_user} 儲存並更新報名資料！"
                    st.session_state[f"scroll_to_name_{fid}"] = True
                    st.rerun()


# ==========================================
# 第三層：後台管理中心（手機與電腦皆可操作）
# ==========================================
with tab_admin:
    st.markdown("## ⚙️ 後台管理中心")

    # 簡易管理員密碼鎖（若 secrets.toml 有設定 admin_password）
    expected_pwd = ""
    try:
        expected_pwd = str(st.secrets.get("admin_password", "")).strip()
    except Exception:
        expected_pwd = ""

    if "admin_unlocked" not in st.session_state:
        st.session_state.admin_unlocked = (expected_pwd == "")

    if not st.session_state.admin_unlocked:
        pwd_input = st.text_input("請輸入後台管理密碼", type="password")
        if st.button("解鎖後台", type="primary"):
            if pwd_input == expected_pwd:
                st.session_state.admin_unlocked = True
                st.rerun()
            else:
                st.error("密碼錯誤，請重新輸入。")
    else:
        # 選擇目前要管理的活動專案，或建立新活動專案
        all_forms = sorted(db["forms"], key=lambda x: int(x.get("sort_order", 1)))
        project_options = [f"{f['title']} ({f['form_id']})" for f in all_forms] + ["＋ 建立新活動專案"]
        chosen_proj = st.selectbox("選擇要管理的活動專案", options=project_options)

        if chosen_proj == "＋ 建立新活動專案":
            st.markdown("### 建立新活動專案（例如園遊會、野外禮拜）")
            with st.form("create_new_project_form"):
                nf_title = st.text_input("活動主標題", placeholder="例如：2027年聖誕節園遊會")
                nf_id = st.text_input(
                    "活動代號（英文/數字，不可重複）",
                    value=f"PROJ-{datetime.datetime.now().strftime('%Y%m%d%H%M')}",
                )
                nf_sub = st.text_area("活動說明文字", height=70)
                nf_roles = st.text_input(
                    "預設項目與名額",
                    value="上午場:10, 下午場:10",
                )
                nf_collapse = st.checkbox("依上半年／下半年摺疊場次（適合全年性服事）", value=False)
                nf_vis = st.selectbox("首頁可見性", ["PUBLIC（公開顯示）", "INVITE_CODE（需邀請碼才顯示）"])
                nf_code = st.text_input("專屬邀請碼（選填，僅 INVITE_CODE 模式需要）")

                if st.form_submit_button("✅ 建立活動專案", type="primary"):
                    if not nf_title.strip() or not nf_id.strip():
                        st.error("請填寫活動主標題與代號。")
                    elif any(f["form_id"] == nf_id.strip() for f in db["forms"]):
                        st.error("此活動代號已存在，請換一個。")
                    else:
                        db["forms"].append(
                            {
                                "form_id": nf_id.strip(),
                                "title": nf_title.strip(),
                                "subtitle": nf_sub.strip(),
                                "default_roles": nf_roles.strip() or "報名:20",
                                "collapse_half_year": nf_collapse,
                                "visibility": "INVITE_CODE" if "INVITE_CODE" in nf_vis else "PUBLIC",
                                "invite_code": nf_code.strip(),
                                "custom_fields": [],
                                "active": True,
                                "sort_order": len(db["forms"]) + 1,
                            }
                        )
                        persist_db()
                        _cfg_url = get_configured_app_url()
                        _nf_code_clean = nf_code.strip()
                        _nf_vis_code = 'INVITE_CODE' if 'INVITE_CODE' in nf_vis else 'PUBLIC'
                        st.session_state['latest_created_invite_bundle'] = {
                            'title': nf_title.strip(),
                            'form_id': nf_id.strip(),
                            'invite_code': _nf_code_clean,
                            'bytes': generate_event_invite_card(
                                title=nf_title.strip(),
                                subtitle=nf_sub.strip(),
                                roles_quota=nf_roles.strip() or '報名:20',
                                visibility_label='需邀請碼' if _nf_vis_code == 'INVITE_CODE' else '公開顯示',
                                app_url=_cfg_url,
                            ),
                        }
                        st.success(f"已建立新活動專案：{nf_title.strip()}")
        if chosen_proj == '＋ 建立新活動專案' and st.session_state.get('latest_created_invite_bundle'):
            _b_info = st.session_state['latest_created_invite_bundle']
            st.divider()
            st.markdown('### 🖼️ 新建活動邀請卡與超連結')
            render_invite_card_and_link_panel(
                card_bytes=_b_info['bytes'],
                title=_b_info['title'],
                form_id=_b_info['form_id'],
                invite_code=_b_info['invite_code'],
                state_prefix='created_proj_bundle',
            )
        elif chosen_proj != "＋ 建立新活動專案":
            sel_idx = project_options.index(chosen_proj)
            target_form = all_forms[sel_idx] if 0 <= sel_idx < len(all_forms) else all_forms[0]
            tfid = target_form["form_id"]

            admin_sub = st.radio(
                "管理功能",
                ["1. 場次卡片管理", "2. 活動標題與自訂欄位", "3. 報名紀錄與匯出"],
                horizontal=True,
            )

            # ------------------------------------------
            # 後台子分頁 1：場次卡片管理（自由輸入日期、修改、暫停取消）
            # ------------------------------------------
            if admin_sub == "1. 場次卡片管理":
                with st.expander("📅 參考工具：檢視各月第三個星期日日期"):
                    ref_year = st.number_input("查詢年份", min_value=2025, max_value=2035, value=2027, step=1)
                    sundays_list = get_third_sundays(int(ref_year))
                    st.code("、".join(sundays_list), language="text")

                st.markdown("### ➕ 新增場次卡片")
                with st.form(f"add_ev_{tfid}"):
                    c1, c2 = st.columns(2)
                    with c1:
                        ev_date = st.date_input("場次日期", value=datetime.date(2027, 2, 21))
                        ev_name = st.text_input("場次名稱", placeholder="例如：一般愛宴、春季和會、聖誕聚餐")
                    with c2:
                        ev_badge = st.text_input("標籤徽章（選填）", placeholder="例如：和會、聖誕聚餐")
                        ev_status = st.selectbox("場次狀態", ["OPEN（開放報名）", "CANCELLED（暫停/取消此場）"])
                    ev_roles = st.text_input("工作項目與名額", value=target_form.get("default_roles", ""))
                    ev_note = st.text_input("場次備註（選填）", placeholder="例如：約 40 人份，10:00 集合")

                    if st.form_submit_button("新增此場次卡片", type="primary"):
                        if not ev_name.strip():
                            st.error("請輸入場次名稱。")
                        else:
                            db["events"].append(
                                {
                                    "id": f"EVT-{datetime.datetime.now().strftime('%m%d%H%M%S')}",
                                    "form_id": tfid,
                                    "date": ev_date.isoformat(),
                                    "name": ev_name.strip(),
                                    "badge": ev_badge.strip(),
                                    "note": ev_note.strip(),
                                    "roles_quota": ev_roles.strip(),
                                    "status": "CANCELLED" if "CANCELLED" in ev_status else "OPEN",
                                }
                            )
                            persist_db()
                            st.success(f"已新增：{ev_date.isoformat()} {ev_name.strip()}")
                            st.rerun()

                st.markdown("### 📋 現有場次清單（可修改日期、名額或暫停取消）")
                proj_events = sorted(
                    [e for e in db["events"] if e.get("form_id") == tfid],
                    key=lambda x: str(x.get("date", "")),
                )
                if not proj_events:
                    st.info("此活動尚未建立場次。")
                else:
                    status_label_map = {
                        "OPEN": "🟢 開放報名",
                        "CANCELLED": "🔴 已暫停/取消",
                        "HIDDEN": "⚪ 已隱藏",
                    }
                    for ev in proj_events:
                        eid = ev["id"]
                        st_txt = status_label_map.get(ev.get("status", "OPEN"), "🟢 開放報名")
                        with st.expander(f"{st_txt}｜{format_date_with_weekday(ev.get('date', ''))} {ev.get('name', '')}"):
                            with st.form(f"edit_ev_{eid}"):
                                ec1, ec2 = st.columns(2)
                                with ec1:
                                    try:
                                        init_d = datetime.date.fromisoformat(str(ev.get("date", "2027-01-01")))
                                    except Exception:
                                        init_d = datetime.date(2027, 1, 1)
                                    u_date = st.date_input("場次日期（修改不影響已報名者）", value=init_d, key=f"ud_{eid}")
                                    u_name = st.text_input("場次名稱", value=ev.get("name", ""), key=f"un_{eid}")
                                with ec2:
                                    u_badge = st.text_input("標籤徽章", value=ev.get("badge", ""), key=f"ub_{eid}")
                                    st_opts = ["OPEN", "CANCELLED", "HIDDEN"]
                                    curr_st = ev.get("status", "OPEN") if ev.get("status") in st_opts else "OPEN"
                                    u_status = st.selectbox(
                                        "場次狀態",
                                        options=st_opts,
                                        index=st_opts.index(curr_st),
                                        format_func=lambda x: status_label_map[x],
                                        key=f"us_{eid}",
                                    )
                                u_roles = st.text_input("工作項目與名額", value=ev.get("roles_quota", ""), key=f"ur_{eid}")
                                u_note = st.text_input("場次備註", value=ev.get("note", ""), key=f"unt_{eid}")

                                b1, b2 = st.columns([3, 1])
                                with b1:
                                    save_ev = st.form_submit_button("💾 儲存修改", type="primary")
                                with b2:
                                    del_ev = st.form_submit_button("🗑️ 刪除")

                                if save_ev:
                                    for item in db["events"]:
                                        if item["id"] == eid:
                                            item["date"] = u_date.isoformat()
                                            item["name"] = u_name.strip()
                                            item["badge"] = u_badge.strip()
                                            item["status"] = u_status
                                            item["roles_quota"] = u_roles.strip()
                                            item["note"] = u_note.strip()
                                            break
                                    # 同步更新已存在報名紀錄上的顯示日期與場次名稱
                                    for rec in db["records"]:
                                        if rec.get("event_id") == eid:
                                            rec["date"] = u_date.isoformat()
                                            rec["event_name"] = u_name.strip()
                                    persist_db()
                                    st.success("已更新場次設定！")
                                    st.rerun()

                                if del_ev:
                                    db["events"] = [item for item in db["events"] if item["id"] != eid]
                                    db["records"] = [rec for rec in db["records"] if rec.get("event_id") != eid]
                                    persist_db()
                                    st.success("已永久刪除此場次。")
                                    st.rerun()

            # ------------------------------------------
            # 後台子分頁 2：活動標題、可見性與自訂額外欄位（便當/個資等）
            # ------------------------------------------
            elif admin_sub == "2. 活動標題與自訂欄位":
                with st.form(f"edit_form_meta_{tfid}"):
                    ef_title = st.text_input("活動主標題", value=target_form.get("title", ""))
                    ef_sub = st.text_area("活動說明文字", value=target_form.get("subtitle", ""), height=70)
                    ef_roles = st.text_input("新增場次時的預設項目與名額", value=target_form.get("default_roles", ""))
                    ef_collapse = st.checkbox(
                        "依上半年（1–6月）／下半年（7–12月）摺疊場次",
                        value=bool(target_form.get("collapse_half_year", True)),
                    )
                    ef_active = st.checkbox(
                        "在首頁活動牆上架顯示",
                        value=bool(target_form.get("active", True)),
                    )
                    vis_opts = ["PUBLIC", "INVITE_CODE"]
                    curr_vis = target_form.get("visibility", "PUBLIC")
                    ef_vis = st.selectbox(
                        "可見性設定",
                        options=vis_opts,
                        index=vis_opts.index(curr_vis) if curr_vis in vis_opts else 0,
                        format_func=lambda x: "公開顯示（所有人可見）" if x == "PUBLIC" else "專屬邀請碼（輸入邀請碼才顯示）",
                    )
                    ef_code = st.text_input("專屬邀請碼（選填）", value=target_form.get("invite_code", ""))

                    if st.form_submit_button("💾 儲存活動基本設定", type="primary"):
                        for fm in db["forms"]:
                            if fm["form_id"] == tfid:
                                fm["title"] = ef_title.strip() or fm["title"]
                                fm["subtitle"] = ef_sub.strip()
                                fm["default_roles"] = ef_roles.strip()
                                fm["collapse_half_year"] = ef_collapse
                                fm["active"] = ef_active
                                fm["visibility"] = ef_vis
                                fm["invite_code"] = ef_code.strip()
                                break
                        persist_db()
                        st.success("活動設定已更新！")
                        st.rerun()

                st.markdown('### 🖼️ 生成此活動邀請卡與超連結')
                if st.button('🎨 生成此活動邀請卡（PNG）與超連結', key=f'gen_card_{tfid}'):
                    _cfg_url = get_configured_app_url()
                    st.session_state[f'existing_invite_bundle_{tfid}'] = {
                        'title': target_form.get('title', '活動邀請卡'),
                        'form_id': tfid,
                        'invite_code': target_form.get('invite_code', ''),
                        'bytes': generate_event_invite_card(
                            title=target_form.get('title', ''),
                            subtitle=target_form.get('subtitle', ''),
                            roles_quota=target_form.get('default_roles', ''),
                            visibility_label='需邀請碼' if target_form.get('visibility') == 'INVITE_CODE' else '公開顯示',
                            app_url=_cfg_url,
                        ),
                    }
                if st.session_state.get(f'existing_invite_bundle_{tfid}'):
                    _ex_b = st.session_state[f'existing_invite_bundle_{tfid}']
                    render_invite_card_and_link_panel(
                        card_bytes=_ex_b['bytes'],
                        title=_ex_b['title'],
                        form_id=_ex_b['form_id'],
                        invite_code=_ex_b['invite_code'],
                        state_prefix=f'ex_proj_bundle_{tfid}',
                    )
                st.divider()
                st.markdown("### 🧩 活動額外自訂欄位（選用，如便當、素食、保險個資）")
                st.caption("一般愛餐不需額外欄位；未來辦園遊會或野外禮拜時，可在此自由增刪。")

                curr_cfs = list(target_form.get("custom_fields", []))
                if curr_cfs:
                    for idx, cf in enumerate(curr_cfs):
                        c_a, c_b = st.columns([4, 1])
                        with c_a:
                            opt_text = f" | 選項：{cf.get('options')}" if cf.get("options") else ""
                            st.write(f"**{idx+1}. {cf.get('name')}**（類型：`{cf.get('type')}`{opt_text}）")
                        with c_b:
                            if st.button("移除", key=f"del_cf_{tfid}_{idx}"):
                                curr_cfs.pop(idx)
                                for fm in db["forms"]:
                                    if fm["form_id"] == tfid:
                                        fm["custom_fields"] = curr_cfs
                                        break
                                persist_db()
                                st.rerun()

                with st.form(f"add_cf_form_{tfid}"):
                    ncf_name = st.text_input("新增欄位名稱", placeholder="例如：是否需要便當？、餐點偏好、身分證字號")
                    ncf_type = st.selectbox(
                        "欄位類型",
                        ["checkbox", "select", "text"],
                        format_func=lambda x: {"checkbox": "勾選題（是/否）", "select": "單選下拉（自訂選項）", "text": "文字輸入"}[x],
                    )
                    ncf_opts = st.text_input("若為「單選下拉」，請填選項（逗號分隔）", placeholder="例如：葷食, 蛋奶素, 全素, 不需要")
                    if st.form_submit_button("➕ 新增自訂欄位"):
                        if not ncf_name.strip():
                            st.error("請輸入欄位名稱。")
                        else:
                            curr_cfs.append(
                                {
                                    "name": ncf_name.strip(),
                                    "type": ncf_type,
                                    "options": ncf_opts.strip(),
                                }
                            )
                            for fm in db["forms"]:
                                if fm["form_id"] == tfid:
                                    fm["custom_fields"] = curr_cfs
                                    break
                            persist_db()
                            st.success(f"已新增欄位：{ncf_name.strip()}")
                            st.rerun()

            # ------------------------------------------
            # 後台子分頁 3：報名紀錄、異動歷程與服事表匯出
            # ------------------------------------------
            else:
                summary_df = build_summary_dataframe(target_form, db)
                st.markdown("### 📊 服事／活動總表預覽")
                if summary_df.empty:
                    st.info("目前尚無場次資料。")
                else:
                    st.dataframe(summary_df, use_container_width=True, hide_index=True)

                    dl1, dl2 = st.columns(2)
                    with dl1:
                        st.download_button(
                            label="📥 下載 Excel 總表（.xlsx）",
                            data=export_excel_bytes(summary_df),
                            file_name=f"{tfid}_服事總表.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                    with dl2:
                        st.download_button(
                            label="🖼️ 下載總表圖片（.png）",
                            data=export_png_bytes(
                                summary_df,
                                target_form.get("title", "服事總表"),
                                target_form.get("subtitle", ""),
                            ),
                            file_name=f"{tfid}_服事總表.png",
                            mime="image/png",
                        )

                st.divider()
                st.markdown("### 👥 報名統計與明細")
                proj_recs = [r for r in db["records"] if r.get("form_id") == tfid]
                if proj_recs:
                    rec_df = pd.DataFrame(proj_recs)
                    counts = rec_df["member_name"].value_counts()
                    stat_df = pd.DataFrame({"姓名": counts.index, "報名次數": counts.values})
                    st.dataframe(stat_df, use_container_width=True, hide_index=True)

                    with st.expander("檢視完整報名明細（含自訂欄位）"):
                        disp_cols = ["date", "event_name", "role", "member_name", "note", "custom_answers", "updated_at"]
                        avail_cols = [c for c in disp_cols if c in rec_df.columns]
                        st.dataframe(rec_df[avail_cols], use_container_width=True, hide_index=True)
                else:
                    st.caption("目前尚無人報名此活動。")

                st.divider()
                st.markdown("### 🕒 修改 / 取消異動歷程")
                proj_logs = [lg for lg in db["audit_logs"] if lg.get("form_id") == tfid]
                if proj_logs:
                    logs_df = pd.DataFrame(list(reversed(proj_logs)))
                    st.dataframe(logs_df[["timestamp", "member_name", "action", "detail"]], use_container_width=True, hide_index=True)
                else:
                    st.caption("目前尚無異動紀錄。")
