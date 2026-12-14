from flask import Flask, render_template, request, send_file, jsonify
from werkzeug.utils import secure_filename
from pathlib import Path
import io, os, shutil, subprocess, tempfile, zipfile

from pypdf import PdfReader, PdfWriter
from PIL import Image
import pymupdf as fitz

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB per request

ALLOWED = {".pdf", ".doc", ".docx", ".jpg", ".jpeg", ".png", ".webp"}


def get_upload(name="file"):
    f = request.files.get(name)
    if not f or not f.filename:
        raise ValueError("Pilih file terlebih dahulu.")
    safe_name = secure_filename(f.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED:
        raise ValueError("Jenis file belum didukung.")
    return f, ext


def send_bytes(data, download_name, mimetype=None):
    return send_file(io.BytesIO(data), as_attachment=True,
                     download_name=download_name, mimetype=mimetype)


def parse_page_selection(value, page_count):
    """Parse page selections such as 1,3-5 and return zero-based indexes."""
    selected = set()
    try:
        parts = [part.strip() for part in value.split(",") if part.strip()]
        if not parts:
            raise ValueError
        for part in parts:
            if "-" in part:
                bounds = part.split("-", 1)
                start, end = int(bounds[0].strip()), int(bounds[1].strip())
                if start < 1 or end < start or end > page_count:
                    raise ValueError
                selected.update(range(start - 1, end))
            else:
                page = int(part)
                if page < 1 or page > page_count:
                    raise ValueError
                selected.add(page - 1)
    except (TypeError, ValueError):
        raise ValueError(f"Format halaman tidak valid. Gunakan contoh 1,3-5 (rentang 1 sampai {page_count}).")
    return sorted(selected)


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/health")
def health():
    return jsonify(status="ok", app="PDFKu")


@app.post("/api/merge")
def merge_pdf():
    files = request.files.getlist("files")
    if len(files) < 2:
        return jsonify(error="Pilih sedikitnya dua file PDF."), 400
    writer = PdfWriter()
    try:
        with tempfile.TemporaryDirectory() as td:
            for i, f in enumerate(files):
                if Path(secure_filename(f.filename or "")).suffix.lower() != ".pdf":
                    return jsonify(error="Semua file harus PDF."), 400
                p = Path(td) / f"{i}.pdf"
                f.save(p)
                for page in PdfReader(str(p)).pages:
                    writer.add_page(page)
            out = io.BytesIO()
            writer.write(out)
            return send_bytes(out.getvalue(), "hasil_gabung.pdf", "application/pdf")
    except Exception as e:
        return jsonify(error="Tidak dapat menggabungkan PDF. Pastikan semua file valid, tidak rusak, dan tidak dilindungi kata sandi."), 400


@app.post("/api/split")
def split_pdf():
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            return jsonify(error="Unggah file PDF."), 400
        start, end = int(request.form.get("start", "1")), int(request.form.get("end", "1"))
        reader = PdfReader(f.stream)
        if start < 1 or end < start or end > len(reader.pages):
            raise ValueError(f"Rentang halaman harus 1 sampai {len(reader.pages)}.")
        writer = PdfWriter()
        for i in range(start - 1, end):
            writer.add_page(reader.pages[i])
        buf = io.BytesIO()
        writer.write(buf)
        return send_bytes(buf.getvalue(), "hasil_pisah.pdf", "application/pdf")
    except Exception as e:
        return jsonify(error=str(e)), 400


@app.post("/api/compress")
def compress_pdf():
    """Optimize PDF streams and recompress embedded images with PyMuPDF."""
    doc = None
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            return jsonify(error="Unggah file PDF."), 400

        source = f.read()
        if not source:
            return jsonify(error="File PDF kosong."), 400

        doc = fitz.open(stream=source, filetype="pdf")
        if doc.needs_pass:
            return jsonify(error="PDF dilindungi kata sandi. Buka kunci PDF terlebih dahulu, lalu coba lagi."), 400
        if doc.page_count == 0:
            return jsonify(error="PDF tidak memiliki halaman yang dapat diproses."), 400

        # Recompress embedded images as well as optimizing PDF objects/streams.
        # This is more effective for scanned/image-heavy PDFs than only
        # compressing page content streams with pypdf.
        try:
            doc.rewrite_images(
                dpi_threshold=160,
                dpi_target=150,
                quality=78,
                lossy=True,
                lossless=True,
                bitonal=False,
                color=True,
                gray=True,
            )
        except Exception:
            # Still attempt structural optimization if image rewriting is unsupported
            # for a particular PDF feature.
            pass

        output = io.BytesIO()
        doc.save(
            output,
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            use_objstms=1,
        )
        result = output.getvalue()
        if not result:
            return jsonify(error="PDF hasil kompresi kosong. Coba gunakan file PDF lain."), 400
        response = send_bytes(result, "pdf_terkompres.pdf", "application/pdf")
        response.headers["X-PDFKu-Original-Bytes"] = str(len(source))
        response.headers["X-PDFKu-Compressed-Bytes"] = str(len(result))
        return response
    except Exception as e:
        app.logger.exception("Kompresi PDF gagal")
        return jsonify(error=f"Kompresi PDF gagal: {str(e)[:240]}. Pastikan PDF tidak rusak atau terkunci."), 400
    finally:
        if doc is not None:
            doc.close()


@app.post("/api/rotate")
def rotate_pdf():
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            return jsonify(error="Unggah file PDF."), 400
        angle = int(request.form.get("angle", "90"))
        if angle not in (90, 180, 270):
            return jsonify(error="Pilih putaran 90, 180, atau 270 derajat."), 400
        reader, writer = PdfReader(f.stream), PdfWriter()
        for page in reader.pages:
            page.rotate(angle)
            writer.add_page(page)
        buf = io.BytesIO()
        writer.write(buf)
        return send_bytes(buf.getvalue(), "pdf_diputar.pdf", "application/pdf")
    except Exception as e:
        return jsonify(error=f"Tidak dapat memutar PDF: {e}"), 400


@app.post("/api/jpg-to-pdf")
def jpg_to_pdf():
    files, images = request.files.getlist("files"), []
    if not files:
        return jsonify(error="Pilih satu atau lebih gambar."), 400
    try:
        for f in files:
            images.append(Image.open(f.stream).convert("RGB"))
        buf = io.BytesIO()
        images[0].save(buf, format="PDF", save_all=True, append_images=images[1:])
        return send_bytes(buf.getvalue(), "gambar_ke_pdf.pdf", "application/pdf")
    except Exception as e:
        return jsonify(error=f"Gagal mengubah gambar: {e}"), 400
    finally:
        for im in images:
            im.close()


@app.post("/api/pdf-to-jpg")
def pdf_to_jpg():
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            return jsonify(error="Unggah file PDF."), 400
        doc = fitz.open(stream=f.read(), filetype="pdf")
        mem = io.BytesIO()
        with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
            for i, page in enumerate(doc):
                pix = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
                z.writestr(f"halaman_{i+1}.jpg", pix.tobytes("jpeg"))
        doc.close()
        return send_bytes(mem.getvalue(), "hasil_pdf_ke_jpg.zip", "application/zip")
    except Exception as e:
        return jsonify(error=f"Gagal mengubah PDF: {e}"), 400


@app.post("/api/pdf-to-word")
def pdf_to_word():
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            return jsonify(error="Unggah file PDF."), 400
        from pdf2docx import Converter
        with tempfile.TemporaryDirectory() as td:
            src, dst = Path(td) / "input.pdf", Path(td) / "hasil.docx"
            f.save(src)
            cv = Converter(str(src))
            try:
                cv.convert(str(dst))
            finally:
                cv.close()
            if not dst.exists():
                raise ValueError("Dokumen Word hasil konversi tidak terbentuk.")
            data = dst.read_bytes()  # Read before TemporaryDirectory is removed.
        return send_bytes(data, "hasil_konversi.docx",
                          "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    except Exception as e:
        return jsonify(error=f"Konversi gagal. PDF hasil pindai mungkin memerlukan OCR. Detail: {e}"), 400


@app.post("/api/word-to-pdf")
def word_to_pdf():
    try:
        f, ext = get_upload()
        if ext not in (".docx", ".doc"):
            return jsonify(error="Unggah file Word (.docx atau .doc)."), 400
        soffice = shutil.which("libreoffice") or shutil.which("soffice")
        if not soffice:
            return jsonify(error="Fitur Word ke PDF memerlukan LibreOffice pada server."), 501
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / secure_filename(f.filename)
            f.save(src)
            subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", td, str(src)],
                           check=True, capture_output=True, timeout=90)
            dst = src.with_suffix(".pdf")
            if not dst.exists():
                raise ValueError("File PDF hasil konversi tidak ditemukan.")
            data = dst.read_bytes()  # Read before TemporaryDirectory is removed.
        return send_bytes(data, "hasil_konversi.pdf", "application/pdf")
    except subprocess.TimeoutExpired:
        return jsonify(error="Konversi Word terlalu lama. Coba file yang lebih kecil."), 400
    except Exception as e:
        return jsonify(error=f"Konversi Word gagal: {e}"), 400


@app.post("/api/remove-pages")
def remove_pages():
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            raise ValueError("Unggah file PDF.")
        reader = PdfReader(f.stream)
        if reader.is_encrypted:
            raise ValueError("PDF dilindungi kata sandi. Buka kunci file terlebih dahulu.")
        remove_indexes = set(parse_page_selection(request.form.get("pages", ""), len(reader.pages)))
        if len(remove_indexes) >= len(reader.pages):
            raise ValueError("Tidak boleh menghapus semua halaman dokumen.")
        writer = PdfWriter()
        for i, page in enumerate(reader.pages):
            if i not in remove_indexes:
                writer.add_page(page)
        buf = io.BytesIO()
        writer.write(buf)
        return send_bytes(buf.getvalue(), "halaman_dihapus.pdf", "application/pdf")
    except Exception as e:
        return jsonify(error=str(e)), 400


@app.post("/api/watermark")
def watermark_pdf():
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            raise ValueError("Unggah file PDF.")
        text = (request.form.get("text") or "").strip()
        if not text:
            raise ValueError("Masukkan teks watermark.")
        if len(text) > 80:
            raise ValueError("Teks watermark maksimal 80 karakter.")
        doc = fitz.open(stream=f.read(), filetype="pdf")
        for page in doc:
            rect = page.rect
            page.insert_textbox(
                fitz.Rect(rect.width * 0.12, rect.height * 0.43,
                          rect.width * 0.88, rect.height * 0.57),
                text,
                fontsize=min(34, max(18, rect.width / 18)),
                fontname="helv",
                color=(0.72, 0.72, 0.72),
                align=1,
                overlay=True,
            )
        data = doc.tobytes(deflate=True)
        doc.close()
        return send_bytes(data, "pdf_dengan_watermark.pdf", "application/pdf")
    except Exception as e:
        return jsonify(error=f"Gagal menambahkan watermark: {e}"), 400


@app.post("/api/page-numbers")
def page_numbers():
    try:
        f, ext = get_upload()
        if ext != ".pdf":
            return jsonify(error="Unggah file PDF."), 400
        doc = fitz.open(stream=f.read(), filetype="pdf")
        for i, page in enumerate(doc):
            rect = page.rect
            page.insert_text((rect.width / 2 - 10, rect.height - 24), str(i + 1),
                             fontsize=10, color=(0.25, 0.25, 0.25))
        data = doc.tobytes()
        doc.close()
        return send_bytes(data, "pdf_dengan_nomor.pdf", "application/pdf")
    except Exception as e:
        return jsonify(error=f"Tidak dapat menambahkan nomor halaman: {e}"), 400


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Ukuran file terlalu besar. Batas saat ini 100 MB per permintaan."), 413


@app.errorhandler(500)
def server_error(_):
    return jsonify(error="Terjadi kesalahan pada server saat memproses file."), 500


if __name__ == "__main__":
    # Local development only. Production uses Gunicorn (see Procfile).
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
