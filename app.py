import streamlit as st
import streamlit.components.v1 as components
import cv2
import numpy as np
import re
import json
import base64
import requests
import urllib.parse

# 페이지 설정
st.set_page_config(page_title="증명사진 수집 시스템", page_icon="📸")

# 세션 상태 초기화
defaults = {
    "photo_groups": None,
    "selected_photo_idx": 0,
    "selected_style_idx": 0,
    "rotation_deg": 0,
    "student_meta": ("", ""),
    "final_uploaded": None,
    "uploader_key": 0,
    "share_url": "",
    "qr_api_url": "",
    "qr_bytes": None,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

def reset_scan_state():
    """재업로드/재촬영을 위해 스캔 상태 초기화"""
    st.session_state["photo_groups"] = None
    st.session_state["selected_photo_idx"] = 0
    st.session_state["selected_style_idx"] = 0
    st.session_state["rotation_deg"] = 0
    st.session_state["final_uploaded"] = None
    st.session_state["uploader_key"] += 1

def get_request_headers():
    """현재 접속 헤더 반환"""
    try:
        ctx = getattr(st, "context", None)
        if ctx and hasattr(ctx, "headers"):
            return ctx.headers
    except Exception:
        pass
    return {}

def get_current_base_url():
    """현재 Streamlit 앱의 도메인(Base URL) 감지"""
    headers = get_request_headers()
    host = headers.get("host", "")
    proto = headers.get("x-forwarded-proto", "https")
    return f"{proto}://{host}" if host else ""

# --- 카카오톡 인앱 브라우저 접속 감지 ---
user_agent = get_request_headers().get("user-agent", "").upper()
if "KAKAOTALK" in user_agent:
    st.error(
        "🚨 **카카오톡 내부 브라우저에서는 사진 촬영 및 업로드가 막힐 수 있습니다!**\n\n"
        "화면 우측 하단 **`⋮` (점 세 개)** 버튼을 누르고 **`다른 브라우저로 열기`** (크롬 / 사파리 / 삼성 인터넷)를 선택해 주세요."
    )

# 1. URL 주소에서 선생님 고유 코드(?t=...) 파싱 (JSON 및 기존 단순 URL 호환)
current_code = st.query_params.get("t", "")
target_gas_url = ""
target_pin = ""

if current_code:
    try:
        decoded_str = base64.urlsafe_b64decode(current_code.encode("utf-8")).decode("utf-8")
        if decoded_str.startswith("{"):
            cfg = json.loads(decoded_str)
            target_gas_url = cfg.get("u", "")
            target_pin = cfg.get("p", "")
        else:
            target_gas_url = decoded_str
    except Exception:
        target_gas_url = ""
elif "gas_url" in st.secrets:
    target_gas_url = st.secrets["gas_url"]
    target_pin = st.secrets.get("secret_pin", "")

st.title("📸 증명사진 수집 및 자동 스캔")
st.write("학번과 이름을 입력하고 증명사진을 올리면, 나이스(NEIS) 규격에 맞게 자동 스캔하여 선생님께 제출할 수 있습니다.")

# --- ⚙️ [선생님 전용 영역] 다이렉트 URL & QR 코드 배포 센터 ---
if st.session_state.get("is_teacher_creator", False) and current_code:
    with st.container():
        st.success("🎉 **우리 반 전용 접속 링크와 QR 코드가 생성되었습니다!**")
        
        if not st.session_state["share_url"] or not st.session_state["qr_api_url"]:
            detected_base = get_current_base_url() or "https://share.streamlit.io"
            direct_url = f"{detected_base}/?t={current_code}"
            qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&margin=10&data={urllib.parse.quote(direct_url)}"
            
            st.session_state["share_url"] = direct_url
            st.session_state["qr_api_url"] = qr_url
            try:
                st.session_state["qr_bytes"] = requests.get(qr_url, timeout=5).content
            except Exception:
                st.session_state["qr_bytes"] = None

        s_url = st.session_state["share_url"]
        qr_url = st.session_state["qr_api_url"]
        qr_bytes = st.session_state["qr_bytes"]

        qr_col, link_col = st.columns([1, 1.4])
        with qr_col:
            st.image(qr_url, width=220, caption="교실 TV / 가정통신문용 QR 코드")
            copy_qr_html = f"""
            <div style="margin-top: 5px; margin-bottom: 8px;">
                <button id="copyQrBtn" onclick="copyQrImage()" style="
                    width: 220px; padding: 8px 12px; background-color: #ff4b4b; color: white;
                    border: none; border-radius: 6px; font-size: 13px; font-weight: bold; cursor: pointer;">
                    📋 QR 코드 이미지 복사
                </button>
            </div>
            <script>
            async function copyQrImage() {{
                const btn = document.getElementById('copyQrBtn');
                try {{
                    btn.innerText = '⏳ 복사 중...';
                    const response = await fetch('{qr_url}');
                    const blob = await response.blob();
                    await navigator.clipboard.write([new ClipboardItem({{ [blob.type]: blob }})]);
                    btn.innerText = '✅ 복사 완료! (Ctrl+V)';
                    setTimeout(() => {{ btn.innerText = '📋 QR 코드 이미지 복사'; }}, 3000);
                }} catch (err) {{
                    btn.innerText = '⚠️ 복사 실패 (아래 다운로드 이용)';
                    setTimeout(() => {{ btn.innerText = '📋 QR 코드 이미지 복사'; }}, 3000);
                }}
            }}
            </script>
            """
            components.html(copy_qr_html, height=48)
            
            if qr_bytes:
                st.download_button(
                    label="💾 QR 코드 이미지 다운로드 (PNG)",
                    data=qr_bytes,
                    file_name="우리반_증명사진_제출_QR코드.png",
                    mime="image/png"
                )

        with link_col:
            st.markdown("### 🔗 학생 배포용 접속 링크")
            st.code(s_url, language=None)
            copy_url_html = f"""
            <div style="margin-bottom: 12px;">
                <button id="copyUrlBtn" onclick="copyTextUrl()" style="
                    padding: 7px 14px; background-color: #2e7bcf; color: white;
                    border: none; border-radius: 6px; font-size: 13px; font-weight: bold; cursor: pointer;">
                    📋 접속 링크 복사하기
                </button>
            </div>
            <script>
            function copyTextUrl() {{
                const btn = document.getElementById('copyUrlBtn');
                navigator.clipboard.writeText('{s_url}').then(() => {{
                    btn.innerText = '✅ 링크 복사 완료!';
                    setTimeout(() => {{ btn.innerText = '📋 접속 링크 복사하기'; }}, 2500);
                }});
            }}
            </script>
            """
            components.html(copy_url_html, height=42)

            st.markdown(
                "**💡 배포 팁:**\n"
                "- **학급 단톡방 / 알림장:** 파란색 `접속 링크 복사`로 공유해 주세요.\n"
                "- **가정통신문:** 빨간색 `QR 코드 이미지 복사` 후 한글(HWP)에서 `Ctrl + V`.\n"
                "- **교실 TV:** 이 화면의 QR 코드를 띄워두면 학생들이 바로 촬영합니다."
            )
            if st.button("👀 학생 제출 화면 확인하기 (안내창 닫기)", type="secondary"):
                st.session_state["is_teacher_creator"] = False
                st.rerun()

# 전용 링크가 없는 기본 주소로 접속했을 때만 선생님 설정창 표시
if not current_code:
    with st.expander("⚙️ [선생님 전용] 우리 반 전용 수집 링크 만들기", expanded=True):
        st.markdown("본인의 **구글 앱스크립트(GAS) 웹 앱 URL**을 입력하시면, 우리 반 전용 링크와 QR 코드를 만들어 드립니다.")
        gas_input = st.text_input("구글 앱스크립트(GAS) 웹 앱 URL 입력", value=target_gas_url, type="password")
        pin_input = st.text_input("보안 PIN 번호 (선택, GAS 코드에 설정한 비밀번호와 동일하게 입력)", value=target_pin, type="password")
        
        detected_host = get_current_base_url()
        base_domain_input = st.text_input(
            "현재 웹 앱 기본 주소 (자동 감지됨)", 
            value=detected_host if detected_host else "https://share.streamlit.io"
        )
        
        if st.button("우리 반 전용 링크 & QR 코드 발급하기", type="primary"):
            if not gas_input.strip():
                st.warning("⚠️ 구글 앱스크립트 URL을 입력해주세요!")
            else:
                payload_str = json.dumps({"u": gas_input.strip(), "p": pin_input.strip()}, ensure_ascii=False)
                encoded_code = base64.urlsafe_b64encode(payload_str.encode("utf-8")).decode("utf-8")
                base_clean = base_domain_input.strip().rstrip('/')
                direct_url = f"{base_clean}/?t={encoded_code}"
                
                with st.spinner("링크 및 QR 코드를 생성하고 있습니다..."):
                    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&margin=10&data={urllib.parse.quote(direct_url)}"
                    st.session_state["is_teacher_creator"] = True
                    st.session_state["share_url"] = direct_url
                    st.session_state["qr_api_url"] = qr_url
                    try:
                        st.session_state["qr_bytes"] = requests.get(qr_url, timeout=5).content
                    except Exception:
                        st.session_state["qr_bytes"] = None
                    st.query_params["t"] = encoded_code
                    st.rerun()

# --- 📊 [선생님용] 실시간 제출 현황 확인 ---
if target_gas_url:
    with st.expander("📋 [선생님 전용] 우리 반 제출 현황 확인하기", expanded=False):
        if st.button("🔄 구글 드라이브 제출 명단 불러오기"):
            with st.spinner("제출된 파일 목록을 조회하고 있습니다..."):
                try:
                    res = requests.get(target_gas_url, params={"pin": target_pin}, timeout=10)
                    data = res.json()
                    if data.get("status") == "success":
                        files = sorted(data.get("files", []))
                        st.success(f"현재 총 **{len(files)}명**의 사진이 제출되었습니다.")
                        if files:
                            st.write(", ".join([f"`{f.replace('.jpg', '')}`" for f in files]))
                        else:
                            st.info("아직 제출된 사진이 없습니다.")
                    else:
                        st.error(f"조회 실패: {data.get('message')}")
                except Exception as e:
                    st.error(f"조회 중 오류 발생 (GAS에 doGet 함수가 배포되어 있는지 확인해 주세요): {e}")

st.markdown("---")

# --- 1단계: 학생 정보 및 업로드 방식 선택 ---
st.subheader("1️⃣ 학번·이름 입력 및 업로드 방식 선택")
col1, col2 = st.columns(2)
with col1:
    student_id = st.text_input("학번 5자리 (예: 1학년 5반 1번 → 10501)", max_chars=10)
with col2:
    student_name = st.text_input("이름 (예: 홍길동)", max_chars=10)

upload_mode = st.radio(
    "증명사진 파일 종류를 선택해 주세요:",
    options=[
        "📸 실물 증명사진 찍어서 올리기 (배경 자동 제거 · 여러 스캔본 중 선택)",
        "🖼️ 디지털 증명사진 원본 파일 올리기 (사진관 파일 등 · 스캔 없이 규격만 맞춤)"
    ],
    index=0
)
is_direct_digital_mode = ("디지털 증명사진 원본" in upload_mode)

uploaded_file = None
if is_direct_digital_mode:
    st.caption("💡 사진관에서 받은 이미지 파일이나 이미 여백 없이 잘라진 증명사진 파일을 선택해 주세요.")
    uploaded_file = st.file_uploader(
        "디지털 증명사진 파일 선택 (JPG, PNG)",
        type=['jpg', 'jpeg', 'png'],
        key=f"uploader_{st.session_state['uploader_key']}"
    )
else:
    st.caption("💡 어두운 책상 위에 종이 증명사진을 놓고 네 모서리가 다 보이게 찍어주세요.")
    input_method = st.radio(
        "촬영/업로드 방법:",
        ["📁 스마트폰 갤러리 / 파일에서 선택", "📷 웹 카메라로 지금 바로 찍기"],
        horizontal=True
    )
    if "웹 카메라" in input_method:
        uploaded_file = st.camera_input("책상 위의 증명사진을 정면에서 찍어주세요", key=f"cam_{st.session_state['uploader_key']}")
    else:
        uploaded_file = st.file_uploader(
            "찍어둔 증명사진 파일 선택 (JPG, PNG)",
            type=['jpg', 'jpeg', 'png'],
            key=f"uploader_{st.session_state['uploader_key']}"
        )

# ==========================================================
# 영상 처리, 얼굴 자동 회전 및 나이스(NEIS) 용량 최적화 알고리즘
# ==========================================================
def robust_order_points(pts):
    pts = np.array(pts, dtype="float32").reshape(4, 2)
    center = np.mean(pts, axis=0)
    angles = np.arctan2(pts[:, 1] - center[1], pts[:, 0] - center[0])
    poly = pts[np.argsort(angles)]
    
    l0, l1 = np.linalg.norm(poly[0] - poly[1]), np.linalg.norm(poly[1] - poly[2])
    l2, l3 = np.linalg.norm(poly[2] - poly[3]), np.linalg.norm(poly[3] - poly[0])
    
    if (l0 + l2) / 2.0 <= (l1 + l3) / 2.0:
        cand_a, cand_b = poly, np.roll(poly, -2, axis=0)
    else:
        cand_a, cand_b = np.roll(poly, -1, axis=0), np.roll(poly, -3, axis=0)
        
    return cand_a.astype("float32") if (cand_a[0][1] + cand_a[1][1]) <= (cand_b[0][1] + cand_b[1][1]) else cand_b.astype("float32")

def gentle_deskew(warped, target_w=350, target_h=450, trim_px=3):
    if warped.shape[0] != target_h or warped.shape[1] != target_w:
        warped = cv2.resize(warped, (target_w, target_h), interpolation=cv2.INTER_CUBIC)
    gray_w = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray_w, 40, 120)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=50, minLineLength=70, maxLineGap=10)
    
    angles = []
    if lines is not None:
        for l in lines:
            x1, y1, x2, y2 = np.array(l).flatten()[:4]
            deg = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            if abs(deg) < 8: angles.append(deg)
            elif abs(deg - 180) < 8: angles.append(deg - 180)
            elif abs(deg + 180) < 8: angles.append(deg + 180)
            elif abs(abs(deg) - 90) < 8: angles.append(deg - 90 if deg > 0 else deg + 90)
            
    if len(angles) >= 2:
        tilt = float(np.median(angles))
        if 0.25 <= abs(tilt) < 4.5:
            rot_M = cv2.getRotationMatrix2D((target_w / 2.0, target_h / 2.0), tilt, 1.0)
            warped = cv2.warpAffine(warped, rot_M, (target_w, target_h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            
    if trim_px > 0:
        final = warped[trim_px:target_h-trim_px, trim_px:target_w-trim_px]
        return cv2.resize(final, (target_w, target_h), interpolation=cv2.INTER_CUBIC)
    return warped

def auto_orient_by_face(img, target_w=350, target_h=450):
    """얼굴 인식을 통해 거꾸로 찍힌(180도) 사진을 자동으로 정방향 보정"""
    try:
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        for k in [0, 2, 1, 3]:  # 정방향 -> 180도 -> 90도 -> 270도 순으로 검사
            rotated = np.rot90(img, -k) if k > 0 else img
            gray = cv2.cvtColor(rotated, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
            if len(faces) > 0:
                if rotated.shape[0] != target_h or rotated.shape[1] != target_w:
                    return cv2.resize(rotated, (target_w, target_h), interpolation=cv2.INTER_CUBIC)
                return rotated
    except Exception:
        pass
    return img

def enhance_studio_lighting(img):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8))
    l_blended = cv2.addWeighted(clahe.apply(l_ch), 0.65, l_ch, 0.35, 6)
    bright_img = cv2.cvtColor(cv2.merge((l_blended, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
    gaussian = cv2.GaussianBlur(bright_img, (0, 0), 1.2)
    return cv2.addWeighted(bright_img, 1.25, gaussian, -0.25, 0)

def get_skin_mask(hsv_img):
    return cv2.bitwise_or(
        cv2.inRange(hsv_img, np.array([0, 22, 50], dtype=np.uint8), np.array([25, 195, 255], dtype=np.uint8)),
        cv2.inRange(hsv_img, np.array([170, 22, 50], dtype=np.uint8), np.array([180, 195, 255], dtype=np.uint8))
    )

def is_valid_portrait_candidate(cropped_img):
    h, w = cropped_img.shape[:2]
    gray = cv2.cvtColor(cropped_img, cv2.COLOR_BGR2GRAY).astype("float32")
    hsv = cv2.cvtColor(cropped_img, cv2.COLOR_BGR2HSV)
    skin_mask = get_skin_mask(hsv)
    
    if gray.mean() < 55.0 or gray.mean() > 242.0 or gray.std() < 22.0:
        return False
    center_skin = skin_mask[int(h * 0.18):int(h * 0.75), int(w * 0.20):int(w * 0.80)]
    if not (0.07 <= (center_skin > 0).mean() <= 0.66) or (skin_mask > 0).mean() > 0.50:
        return False
    if (skin_mask[0:int(h * 0.08), :] > 0).mean() > 0.18:
        return False
    gray_roi = cv2.cvtColor(cropped_img[int(h * 0.15):int(h * 0.78), int(w * 0.18):int(w * 0.82)], cv2.COLOR_BGR2GRAY)
    if (cv2.Canny(gray_roi, 45, 140) > 0).sum() < 95:
        return False
    return True

def score_rect_cleanliness(img):
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype("float32")
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype("float32")
    tl_g, tr_g = gray[6:42, 6:42], gray[6:42, w-42:w-6]
    tl_s, tr_s = hsv[6:42, 6:42, 1], hsv[6:42, w-42:w-6, 1]
    lr_diff = abs(float(tl_g.mean()) - float(tr_g.mean())) + abs(float(tl_s.mean()) - float(tr_s.mean()))
    return min(float(tl_g.mean()), float(tr_g.mean())) - lr_diff * 1.6 - max(float(tl_g.std()), float(tr_g.std())) * 1.2

def build_3_scan_styles_for_cluster(image, cluster_items):
    target_w, target_h = 350, 450
    dst = np.array([[0, 0], [target_w-1, 0], [target_w-1, target_h-1], [0, target_h-1]], dtype="float32")
    max_area = max(x['area'] for x in cluster_items)
    valid_items = [x for x in cluster_items if x['area'] >= max_area * 0.60]
    
    all_candidates = []
    for item in valid_items[:5]:
        hull = item['cnt']
        peri = cv2.arcLength(hull, True)
        
        r_pts = robust_order_points(cv2.boxPoints(cv2.minAreaRect(hull)).astype("float32"))
        w_r = gentle_deskew(cv2.warpPerspective(image, cv2.getPerspectiveTransform(r_pts, dst), (target_w, target_h), flags=cv2.INTER_CUBIC), target_w, target_h, trim_px=3)
        if is_valid_portrait_candidate(w_r):
            all_candidates.append((score_rect_cleanliness(w_r), w_r))
            
        for eps in [0.02, 0.025, 0.03]:
            approx = cv2.approxPolyDP(hull, eps * peri, True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                ordered = robust_order_points(approx.reshape(4, 2).astype("float32"))
                w_p = gentle_deskew(cv2.warpPerspective(image, cv2.getPerspectiveTransform(ordered, dst), (target_w, target_h), flags=cv2.INTER_CUBIC), target_w, target_h, trim_px=3)
                if is_valid_portrait_candidate(w_p):
                    all_candidates.append((score_rect_cleanliness(w_p), w_p))
                break
                
    if not all_candidates:
        return None
        
    all_candidates.sort(key=lambda x: x[0], reverse=True)
    style_a = auto_orient_by_face(all_candidates[0][1], target_w, target_h)
    
    tx_tight, ty_tight = int(target_w * 0.05), int(target_h * 0.05)
    style_b = cv2.resize(style_a[ty_tight:target_h-ty_tight, tx_tight:target_w-tx_tight], (target_w, target_h), interpolation=cv2.INTER_CUBIC)
    style_c = enhance_studio_lighting(style_a)
    
    return [
        ("타입 A: 표준 자동 스캔 (추천)", style_a),
        ("타입 B: 테두리 밀착 스캔 (여백 제거)", style_b),
        ("타입 C: 화사한 조명·선명도 보정본", style_c)
    ]

def extract_photo_groups(image, is_digital_mode=False):
    target_w, target_h = 350, 450
    img_h, img_w = image.shape[:2]
    img_area = img_h * img_w
    
    border_concat = np.concatenate([
        image[0:5, :, :].flatten(), image[img_h-5:img_h, :, :].flatten(),
        image[:, 0:5, :].flatten(), image[:, img_w-5:img_w, :].flatten()
    ])
    
    if is_digital_mode or np.mean(border_concat) > 155:
        target_ratio = target_w / float(target_h)
        cur_ratio = img_w / float(img_h)
        if cur_ratio > target_ratio:
            new_w = int(img_h * target_ratio)
            x0 = (img_w - new_w) // 2
            center_cropped = cv2.resize(image[:, x0:x0+new_w], (target_w, target_h), interpolation=cv2.INTER_CUBIC)
        else:
            new_h = int(img_w / target_ratio)
            y0 = (img_h - new_h) // 2
            center_cropped = cv2.resize(image[y0:y0+new_h, :], (target_w, target_h), interpolation=cv2.INTER_CUBIC)
            
        center_cropped = auto_orient_by_face(center_cropped, target_w, target_h)
        tx, ty = int(target_w * 0.04), int(target_h * 0.04)
        margin_trimmed = cv2.resize(center_cropped[ty:target_h-ty, tx:target_w-tx], (target_w, target_h), interpolation=cv2.INTER_CUBIC)
        studio_bright = enhance_studio_lighting(center_cropped)
        
        if is_digital_mode or is_valid_portrait_candidate(center_cropped):
            return [[
                ("타입 A: 원본 비율 유지 스캔 (추천)", center_cropped),
                ("타입 B: 테두리 밀착 스캔 (여백 제거)", margin_trimmed),
                ("타입 C: 화사한 조명·선명도 보정본", studio_bright)
            ]]
            
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    hsv_full = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    
    combined_edge = cv2.bitwise_or(
        cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 21, 5),
        cv2.Canny(blur, 30, 140)
    )
    paper_hsv = cv2.inRange(hsv_full, np.array([0, 0, 135], dtype=np.uint8), np.array([180, 55, 255], dtype=np.uint8))
    _, thresh_bright = cv2.threshold(blur, 130, 255, cv2.THRESH_BINARY)
    _, thresh_otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    
    kernel_5 = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    all_cnts = []
    for m_img in [paper_hsv, thresh_bright, thresh_otsu]:
        closed = cv2.morphologyEx(m_img, cv2.MORPH_CLOSE, kernel_5, iterations=2)
        cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        all_cnts.extend(cnts)
    closed_edge = cv2.morphologyEx(combined_edge, cv2.MORPH_CLOSE, kernel_5, iterations=2)
    cnts_e, _ = cv2.findContours(closed_edge, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    all_cnts.extend(cnts_e)
    
    raw_items = []
    for c in all_cnts:
        hull = cv2.convexHull(c)
        area = cv2.contourArea(hull)
        if not (img_area * 0.012 < area < img_area * 0.65):
            continue
        (cx, cy), (w, h), _ = cv2.minAreaRect(hull)
        if w == 0 or h == 0: continue
        if w > h: w, h = h, w
        if not (0.60 < w / h < 0.95): continue
        raw_items.append({'cnt': hull, 'center': (cx, cy), 'w': w, 'h': h, 'area': area})
        
    if not raw_items: return []
    raw_items.sort(key=lambda x: x['area'], reverse=True)
    
    clusters = []
    for item in raw_items:
        placed = False
        for cl in clusters:
            if np.hypot(item['center'][0] - cl[0]['center'][0], item['center'][1] - cl[0]['center'][1]) < max(item['w'], cl[0]['w']) * 0.65:
                cl.append(item)
                placed = True
                break
        if not placed:
            clusters.append([item])
            
    clusters.sort(key=lambda cl: (cl[0]['center'][1] // 200, cl[0]['center'][0]))
    return [styles for cl in clusters if (styles := build_3_scan_styles_for_cluster(image, cl)) is not None]

def encode_for_neis(img, max_kb=150):
    """나이스(NEIS) 일괄 업로드 용량 제한(150KB 이하)에 맞춰 자동 압축"""
    quality = 92
    while quality >= 50:
        success, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if success and (len(buf) / 1024) <= max_kb:
            return buf.tobytes(), round(len(buf) / 1024, 1)
        quality -= 7
    _, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 50])
    return buf.tobytes(), round(len(buf) / 1024, 1)

def upload_via_gas(file_bytes, file_name, gas_url, pin=""):
    """구글 앱스크립트 웹앱을 통해 개인 드라이브로 전송 (중복 덮어쓰기 지원)"""
    payload = {
        "fileData": base64.b64encode(file_bytes).decode('utf-8'),
        "fileName": file_name,
        "mimeType": "image/jpeg",
        "pin": pin
    }
    response = requests.post(gas_url, json=payload, timeout=20)
    result = response.json()
    if result.get("status") != "success":
        raise Exception(result.get("message", "알 수 없는 전송 오류"))

# --- 1차 스캔 실행 버튼 ---
if st.button("🔍 사진 스캔 및 스캔본 확인하기", type="primary", use_container_width=True):
    st.session_state["photo_groups"] = None
    st.session_state["selected_photo_idx"] = 0
    st.session_state["selected_style_idx"] = 0
    st.session_state["rotation_deg"] = 0
    st.session_state["final_uploaded"] = None
    
    clean_id = re.sub(r'[^0-9]', '', student_id)
    clean_name = student_name.strip().replace(" ", "")
    
    if not target_gas_url:
        st.error("🚨 담임 선생님의 구글 드라이브 연결 정보가 없습니다! 선생님께서 공유해주신 전용 링크로 다시 접속해주세요.")
    elif not re.match(r'^[1-3][0-9]{4}$', clean_id):
        st.warning("⚠️ 학번은 숫자 5자리로 정확히 입력해 주세요! (예: 1학년 5반 1번 → `10501`)")
    elif not clean_name:
        st.warning("⚠️ 이름을 정확히 입력해 주세요!")
    elif uploaded_file is None:
        st.warning("⚠️ 먼저 증명사진 파일을 업로드하거나 촬영해 주세요!")
    else:
        with st.spinner("사진을 분석하여 나이스 규격 스캔본을 생성하고 있습니다..."):
            try:
                file_bytes = np.frombuffer(uploaded_file.getvalue(), np.uint8)
                image = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
                groups = extract_photo_groups(image, is_digital_mode=is_direct_digital_mode)
                
                if not groups:
                    st.error(
                        "🚨 **사진 속에서 증명사진을 감지하지 못했습니다! 다시 촬영해 주세요.**\n\n"
                        "1. 어두운 책상이나 마우스패드 위에 사진을 놓고 **네 모서리가 모두 보이도록** 촬영해 주세요.\n"
                        "2. 사진관에서 받은 원본 파일이라면 위에서 **'🖼️ 디지털 증명사진 원본 파일 올리기'**를 선택해 주세요."
                    )
                else:
                    st.session_state["photo_groups"] = groups
                    st.session_state["student_meta"] = (clean_id, clean_name)
            except Exception as e:
                st.error(f"이미지 분석 중 오류가 발생했습니다: {e}")

# --- 2단계: 다중 사진 선택 & 3가지 스캔 형태 선택 UI ---
if st.session_state["photo_groups"] is not None:
    groups = st.session_state["photo_groups"]
    s_id, s_name = st.session_state["student_meta"]
    
    if len(groups) > 1:
        st.markdown("---")
        st.subheader(f"2️⃣ 감지된 {len(groups)}장의 사진 중 내 사진 고르기")
        p_cols = st.columns(len(groups))
        for p_idx, (p_col, style_list) in enumerate(zip(p_cols, groups)):
            with p_col:
                is_picked = (st.session_state["selected_photo_idx"] == p_idx)
                st.image(style_list[0][1], channels="BGR", caption=f"감지된 사진 #{p_idx + 1}")
                if st.button(f"✅ 사진 #{p_idx + 1} 선택됨" if is_picked else f"사진 #{p_idx + 1} 선택하기",
                             key=f"pick_photo_{p_idx}", type="primary" if is_picked else "secondary", use_container_width=True):
                    st.session_state["selected_photo_idx"] = p_idx
                    st.session_state["selected_style_idx"] = 0
                    st.session_state["rotation_deg"] = 0
                    st.rerun()

    st.markdown("---")
    step_num = "3️⃣" if len(groups) > 1 else "2️⃣"
    st.subheader(f"{step_num} 가장 마음에 드는 스캔 형태를 골라주세요")
    current_styles = groups[st.session_state["selected_photo_idx"]]
    s_cols = st.columns(len(current_styles))
    
    for s_idx, (s_col, (style_title, style_img)) in enumerate(zip(s_cols, current_styles)):
        with s_col:
            is_picked = (st.session_state["selected_style_idx"] == s_idx)
            st.image(style_img, channels="BGR", caption=style_title)
            if st.button("✔️ 이 스캔본 선택됨" if is_picked else "이 스캔본 선택",
                         key=f"pick_style_{s_idx}", type="primary" if is_picked else "secondary", use_container_width=True):
                st.session_state["selected_style_idx"] = s_idx
                st.rerun()

    st.markdown("---")
    final_step_num = "4️⃣" if len(groups) > 1 else "3️⃣"
    st.subheader(f"{final_step_num} 최종 확인 및 제출하기")
    
    chosen_title, chosen_img = current_styles[st.session_state["selected_style_idx"]]
    preview_img = chosen_img.copy()
    rot_k = (st.session_state["rotation_deg"] // 90) % 4
    if rot_k != 0:
        preview_img = cv2.resize(np.rot90(preview_img, -rot_k), (350, 450), interpolation=cv2.INTER_CUBIC)

    prev_c1, prev_c2 = st.columns([1, 1.4])
    with prev_c1:
        st.image(preview_img, channels="BGR", caption=f"최종 제출 미리보기 ({s_id}_{s_name}.jpg)", width=250)
        if st.button("🔃 사진 회전하기 (시계방향 90°)", use_container_width=True):
            st.session_state["rotation_deg"] = (st.session_state["rotation_deg"] + 90) % 360
            st.rerun()
            
    with prev_c2:
        st.markdown(
            f"**📌 선택된 제출 정보**\n"
            f"- **저장될 파일명:** `{s_id}_{s_name}.jpg`\n"
            f"- **규격:** 나이스(NEIS) 표준 (350×450px, 150KB 이하 자동 압축)\n"
            f"- **선택한 스캔 형태:** {chosen_title}\n\n"
            f"이미 제출한 적이 있다면 새 사진으로 **자동 덮어쓰기** 됩니다."
        )
        if st.button("✅ 네, 지금 선택한 스캔본으로 최종 제출합니다!", type="primary", use_container_width=True):
            with st.spinner("나이스 규격으로 최적화하여 선생님 드라이브로 전송 중입니다..."):
                try:
                    neis_bytes, size_kb = encode_for_neis(preview_img, max_kb=150)
                    f_name = f"{s_id}_{s_name}.jpg"
                    upload_via_gas(neis_bytes, f_name, target_gas_url, target_pin)
                    st.session_state["final_uploaded"] = (f_name, preview_img, size_kb)
                    st.session_state["photo_groups"] = None
                    st.rerun()
                except Exception as e:
                    st.error(f"구글 드라이브 전송 중 오류가 발생했습니다: {e}")
                    
        if st.button("🔄 아니오, 사진을 다시 촬영 / 재업로드할게요", type="secondary", use_container_width=True):
            reset_scan_state()
            st.rerun()

# --- 최종 업로드 완료 화면 ---
if st.session_state["final_uploaded"] is not None:
    st.markdown("---")
    f_name, final_img, size_kb = st.session_state["final_uploaded"]
    st.success(f"🎉 **[{f_name}]** ({size_kb}KB) 증명사진이 선생님 구글 드라이브에 성공적으로 제출되었습니다!")
    st.image(final_img, channels="BGR", caption=f"최종 제출 완료 ({f_name})", width=250)
    if st.button("다른 사진 다시 제출하기"):
        reset_scan_state()
        st.rerun()

if current_code and not st.session_state.get("is_teacher_creator", False):
    st.markdown("<br><hr><center><small style='color: gray;'>선생님이신가요? <a href='.' style='color: gray; text-decoration: underline;'>새 링크 만들기</a></small></center>", unsafe_allow_html=True)