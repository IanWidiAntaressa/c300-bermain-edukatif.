import streamlit as st
st.set_page_config(page_title="Keterlibatan Bermain Edukatif", page_icon="🟣", layout="wide")
from core import auth, settings, sso
from ui import theme, login, dashboard, process, roi_page, profiles_page, testing_page
auth.ensure_default_admin()
if settings.SSO_ENABLED:
    # Login dilakukan di web utama; identitas diambil dari cookie sesi yang dibuat oleh /sso/callback.
    sess = sso.get(st.context.cookies.get(sso.COOKIE))
    if not sess:
        theme.apply(); st.markdown('<div class="page-title">Sesi berakhir</div><div class="page-sub">Silakan masuk kembali melalui web utama.</div>'
                                   '<a href="/sso/login" target="_self">Masuk lewat web utama</a>', unsafe_allow_html=True); st.stop()
    st.session_state.auth = {"role": sess["role"], "user": sso.display_name(sess["user"])}
elif "auth" not in st.session_state: login.render(); st.stop()
theme.apply(); role = st.session_state.auth["role"]
PAGES = {"Dashboard": lambda: dashboard.render(role)}
if role == "admin": PAGES.update({"Pemrosesan Video": process.render, "Pengaturan ROI": roi_page.render, "Profil Kamera": profiles_page.render, "Pengujian Akurasi": testing_page.render})
with st.sidebar:
    st.markdown(f'<div class="brand"><div class="logo">{theme.svg("users")}</div><div>Bermain Edukatif<small>C300 · YOLOv8 + ByteTrack</small></div></div>', unsafe_allow_html=True)
    page = st.radio("Menu", list(PAGES), label_visibility="collapsed")
    who = st.session_state.auth.get("user") if settings.SSO_ENABLED else role.title()
    st.markdown(f'<div class="sfoot"><span class="dot"></span>Masuk sebagai <b>{who}</b></div>', unsafe_allow_html=True)
    if settings.SSO_ENABLED:
        st.markdown('<a class="logout-link" href="/sso/logout" target="_self">Keluar</a>', unsafe_allow_html=True)
    elif st.button("Keluar", use_container_width=True): del st.session_state["auth"]; st.rerun()
PAGES[page]()
