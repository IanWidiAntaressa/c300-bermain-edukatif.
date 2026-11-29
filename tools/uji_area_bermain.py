"""Pengujian kuantitatif Monitoring Aktivitas Anak di Area Bermain (untuk Dokumen C500).

Mengambil N sampel frame dari video uji dengan pipeline yang SAMA seperti aplikasi
(YOLOv8n + ByteTrack + titik kaki bottom-center + ROI profil + ZoneCounter), lalu menyimpan:
  - hasil_uji_area_bermain/sampel_XX_tYY.jpg : frame beranotasi (zona, kotak hijau/merah, ID) untuk dokumen
  - hasil_uji_area_bermain/uji_area_bermain.xlsx : status di dalam/luar ROI tiap ID + kolom AKTUAL diisi manual,
    beserta rumus TP/FP/FN, Precision, Recall, F1, dan Counting Accuracy.

Cara pakai (dari folder proyek c300_play):
    pip install openpyxl
    python tools/uji_area_bermain.py videos/kelas.mp4 --start 7 --interval 14 --n 10
    (opsional --profil <id_profil>; bawaan = profil aktif)
"""
import argparse, sys, time, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cv2
from core import config, roi as roimod
from core.counter import ZoneCounter
from core.processor import Processor


def jalankan(video, start, interval, n, profil_id):
    from ultralytics import YOLO
    cfg = config.load()
    pid = profil_id or cfg.get("active_profile")
    profile = roimod.get(pid) if pid else None
    if not profile: sys.exit("Profil ROI tidak ditemukan. Isi --profil atau aktifkan profil di aplikasi.")
    roi = profile["roi"]
    mp = config.MODELS / cfg["model"]; model = YOLO(str(mp) if mp.exists() else cfg["model"])
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened(): sys.exit(f"Video tidak dapat dibuka: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    targets = [round((start + k * interval) * fps) for k in range(n)]
    counter = ZoneCounter(cfg["lost_grace_seconds"]); drawer = Processor()
    out = ROOT / "hasil_uji_area_bermain"; out.mkdir(exist_ok=True)
    rows, idx, s = [], -1, 0
    while s < len(targets):
        ok, frame = cap.read(); idx += 1
        if not ok: break
        H, W = frame.shape[:2]
        r = model.track(frame, persist=True, tracker=cfg["tracker"], classes=[0], conf=cfg["conf"], imgsz=cfg["imgsz"], verbose=False)[0]
        dets = []
        if r.boxes is not None and len(r.boxes):
            ids = r.boxes.id.int().cpu().tolist() if r.boxes.id is not None else [None] * len(r.boxes)
            dets = [(i, tuple(b)) for i, b in zip(ids, r.boxes.xyxy.cpu().numpy().tolist())]
        now = idx / fps                                  # waktu video (bukan jam) agar hasil dapat diulang
        count, inside, _ = counter.update(dets, roi, W, H, now)
        if idx == targets[s]:
            img = drawer._annotate(frame.copy(), roi, dets, inside, count)
            cv2.putText(img, f"Sampel {s + 1} | t = {now:.1f} s", (12, H - 16), 0, 0.8, (255, 255, 255), 3)
            cv2.imwrite(str(out / f"sampel_{s + 1:02d}_t{now:05.1f}.jpg"), img)
            for tid, ins in inside.items():
                rows.append({"sampel": s + 1, "detik": round(now, 1), "id": tid, "sistem": "dalam" if ins else "luar"})
            print(f"Sampel {s + 1:2d} (t={now:5.1f} s): {count} di dalam ROI, {len(inside)} terlacak")
            s += 1
    cap.release()
    if s < n: print(f"Peringatan: video hanya cukup untuk {s} sampel.")
    return rows, [(k + 1, round(targets[k] / fps, 1)) for k in range(s)], out, profile["name"]


def tulis_excel(rows, samples, path, profil):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    isi = PatternFill("solid", fgColor="FFF2CC"); bold = Font(bold=True)
    wb = Workbook()
    d = wb.active; d.title = "Deteksi"
    d.append(["Sampel", "Detik", "Track ID", "Posisi menurut sistem", "Posisi aktual (ISI)", "Posisi benar?"])
    for c in d[1]: c.font = bold
    for i, x in enumerate(rows, start=2):
        d.append([x["sampel"], x["detik"], x["id"], x["sistem"], None, f'=IF(E{i}="","",IF(D{i}=E{i},1,0))'])
        d.cell(i, 5).fill = isi
    last = max(2, len(rows) + 1)
    dv = DataValidation(type="list", formula1='"dalam,luar,bukan anak"', allow_blank=True)
    d.add_data_validation(dv); dv.add(f"E2:E{last}")
    for col, w in zip("ABCDEF", (8, 8, 10, 22, 20, 14)): d.column_dimensions[col].width = w
    s = wb.create_sheet("Per Sampel")
    s.append(["Sampel", "Detik", "Sistem: anak di dalam ROI", "Sistem: di luar ROI",
              "Aktual anak di dalam ROI (ISI)", "TP", "FP", "FN", "Selisih", "Counting Accuracy (%)"])
    for c in s[1]: c.font = bold; c.alignment = Alignment(wrap_text=True, vertical="top")
    R = f"Deteksi!$A$2:$A${last}"; L = f"Deteksi!$D$2:$D${last}"; A = f"Deteksi!$E$2:$E${last}"
    for j, (no, t) in enumerate(samples, start=2):
        s.append([no, t, f'=COUNTIFS({R},$A{j},{L},"dalam")', f'=COUNTIFS({R},$A{j},{L},"luar")', None,
                  f'=COUNTIFS({R},$A{j},{L},"dalam",{A},"dalam")',
                  f'=COUNTIFS({R},$A{j},{L},"dalam",{A},"<>dalam",{A},"<>")',
                  f'=IF(E{j}="","",MAX(0,E{j}-F{j}))',
                  f'=IF(E{j}="","",C{j}-E{j})',
                  f'=IF(E{j}="","",IF(E{j}=0,IF(C{j}=0,100,0),MAX(0,(1-ABS(C{j}-E{j})/E{j})*100)))'])
        s.cell(j, 5).fill = isi
    e = len(samples) + 1; t = e + 2
    s.cell(t, 1, "TOTAL").font = bold
    for col in "CDEFGH": s[f"{col}{t}"] = f"=SUM({col}2:{col}{e})"
    s[f"J{t}"] = f'=IFERROR(AVERAGE(J2:J{e}),"")'
    m = wb.create_sheet("Metrik"); P = "'Per Sampel'!"
    m.append(["Parameter", "Hasil", "Target"])
    for c in m[1]: c.font = bold
    for r in [("Profil ROI", profil, ""),
              ("Jumlah anak aktual di dalam ROI (TP + FN)", f"={P}F{t}+{P}H{t}", ""),
              ("TP", f"={P}F{t}", ""), ("FP", f"={P}G{t}", ""), ("FN", f"={P}H{t}", ""),
              ("Precision (%)", '=IFERROR(B4/(B4+B5)*100,"")', "≥ 80%"),
              ("Recall (%)", '=IFERROR(B4/(B4+B6)*100,"")', "≥ 70%"),
              ("F1-Score (%)", '=IFERROR(2*B7*B8/(B7+B8),"")', "≥ 75%"),
              ("Counting Accuracy rata-rata (%)", f"={P}J{t}", "≥ 80%")]:
        m.append(list(r))
    for row in m.iter_rows(min_row=3, min_col=2, max_col=2):
        for c in row: c.number_format = "0.00"
    m.column_dimensions["A"].width = 44; m.column_dimensions["B"].width = 14
    h = wb.create_sheet("Petunjuk", 0)
    for line in ["CARA MENGISI (kolom kuning):",
                 "1. Buka gambar sampel_XX di folder hasil_uji_area_bermain.",
                 "2. Lembar Deteksi: isi 'Posisi aktual' tiap Track ID: dalam / luar / bukan anak (mis. guru).",
                 "3. Lembar Per Sampel: isi 'Aktual anak di dalam ROI' = jumlah SEMUA anak yang benar-benar di dalam zona",
                 "   pada gambar, TERMASUK yang tidak terdeteksi sistem (agar FN terhitung benar).",
                 "4. Lembar Metrik terisi otomatis.",
                 "Rumus: Precision=TP/(TP+FP), Recall=TP/(TP+FN), F1=2PR/(P+R), Counting Accuracy=(1-|N_sistem-N_aktual|/N_aktual)x100%."]:
        h.append([line])
    h.column_dimensions["A"].width = 110
    wb.save(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--start", type=float, default=7.0)
    ap.add_argument("--interval", type=float, default=14.0); ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--profil", default=None)
    a = ap.parse_args()
    rows, samples, out, nama = jalankan(a.video, a.start, a.interval, a.n, a.profil)
    tulis_excel(rows, samples, out / "uji_area_bermain.xlsx", nama)
    print(f"Selesai. Gambar & Excel tersimpan di: {out}")
