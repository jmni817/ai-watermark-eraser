"""
meta_cleaner.py - 사진 메타데이터(EXIF / XMP / IPTC / C2PA 콘텐츠 자격증명) 검사 및 제거 도구

외부 라이브러리 없이 동작합니다 (Python 3.8+).
픽셀 데이터는 다시 인코딩하지 않고 그대로 복사하므로 화질 손실이 없습니다.

지원 형식: JPEG, PNG, WebP

사용법:
    python meta_cleaner.py scan  사진.jpg [폴더 ...]
    python meta_cleaner.py clean 사진.jpg [폴더 ...]            # 결과: 사진_clean.jpg
    python meta_cleaner.py clean 폴더 -o 출력폴더
    python meta_cleaner.py clean 사진.jpg --inplace             # 원본 덮어쓰기
    python meta_cleaner.py clean 사진.jpg --drop-icc            # 색상 프로파일까지 제거

참고: 이 도구는 파일에 '붙어 있는' 메타데이터만 다룹니다.
픽셀 자체에 새겨진 비가시 워터마크(SynthID 등)는 대상이 아닙니다.
"""

import argparse
import os
import struct
import sys
import zlib

# 메타데이터 안에서 AI 생성/편집 흔적으로 볼 수 있는 키워드
AI_HINTS = [
    b"c2pa", b"jumb", b"contentcredentials",
    b"trainedAlgorithmicMedia", b"compositeWithTrainedAlgorithmicMedia",
    b"algorithmicMedia", b"DigitalSourceType",
    b"Generative", b"Firefly", b"DALL", b"OpenAI", b"Midjourney",
    b"Stable Diffusion", b"stable-diffusion", b"Imagen", b"Gemini", b"Google AI",
    b"parameters", b"prompt", b"negative_prompt", b"ComfyUI", b"NovelAI",
]

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def find_hints(data: bytes):
    low = data.lower()
    return sorted({h.decode() for h in AI_HINTS if h.lower() in low})


# --------------------------------------------------------------------------- JPEG
JPEG_NAMES = {0xE0: "APP0", 0xE1: "APP1", 0xE2: "APP2", 0xEB: "APP11(JUMBF)",
              0xED: "APP13", 0xEE: "APP14", 0xFE: "COM"}


def _jpeg_label(marker, payload):
    if marker == 0xE1:
        if payload.startswith(b"Exif\0"):
            return "EXIF"
        if payload.startswith(b"http://ns.adobe.com/xap/1.0/") or payload.startswith(b"http://ns.adobe.com/xmp/extension/"):
            return "XMP"
    if marker == 0xE2:
        if payload.startswith(b"ICC_PROFILE\0"):
            return "ICC 색상 프로파일"
        if payload.startswith(b"MPF\0"):
            return "MPF(멀티픽처)"
    if marker == 0xEB:
        return "C2PA/JUMBF"
    if marker == 0xED:
        return "IPTC/Photoshop"
    if marker == 0xFE:
        return "주석(COM)"
    if 0xE0 <= marker <= 0xEF:
        return JPEG_NAMES.get(marker, f"APP{marker - 0xE0}")
    return None


def process_jpeg(data: bytes, keep_icc=True):
    """returns (cleaned_bytes, findings[list of (label, size, hints)])"""
    if data[:2] != b"\xff\xd8":
        raise ValueError("JPEG 아님")
    out = bytearray(b"\xff\xd8")
    findings = []
    i = 2
    n = len(data)
    while i < n:
        if data[i] != 0xFF:
            raise ValueError(f"잘못된 JPEG 마커 위치 {i}")
        # 채움 바이트(0xFF 연속) 건너뛰기
        while i < n and data[i] == 0xFF:
            i += 1
        marker = data[i]
        i += 1
        if marker == 0xD9:  # EOI
            out += b"\xff\xd9"
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:  # 길이 없는 마커
            out += bytes([0xFF, marker])
            continue
        seg_len = struct.unpack(">H", data[i:i + 2])[0]
        payload = data[i + 2:i + seg_len]
        seg = bytes([0xFF, marker]) + data[i:i + seg_len]
        i += seg_len

        if marker == 0xDA:  # SOS: 이후는 압축 이미지 데이터 -> 그대로 복사
            out += seg + data[i:]
            break

        label = _jpeg_label(marker, payload)
        drop = False
        if label is not None:
            if marker == 0xE0 and payload.startswith(b"JFIF\0"):
                drop = False  # JFIF 헤더는 유지
            elif marker == 0xEE:
                drop = False  # Adobe APP14: 색 변환 정보라 유지
            elif label == "ICC 색상 프로파일":
                drop = not keep_icc
            else:
                drop = True
            if drop or label in ("ICC 색상 프로파일",):
                findings.append((label, len(payload), find_hints(payload), drop))
        if not drop:
            out += seg
    return bytes(out), findings


# --------------------------------------------------------------------------- PNG
PNG_SIG = b"\x89PNG\r\n\x1a\n"
# 렌더링에 필요한 보조 청크(유지)
PNG_KEEP = {b"PLTE", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"sBIT", b"bKGD",
            b"hIST", b"sPLT", b"pHYs", b"acTL", b"fcTL", b"fdAT", b"cICP",
            b"mDCv", b"cLLi"}
PNG_LABELS = {b"tEXt": "텍스트(tEXt)", b"zTXt": "압축 텍스트(zTXt)", b"iTXt": "국제 텍스트/XMP(iTXt)",
              b"eXIf": "EXIF", b"caBX": "C2PA(caBX)", b"tIME": "수정 시각(tIME)",
              b"iCCP": "ICC 색상 프로파일"}


def _png_text(ctype, payload):
    """텍스트 청크 내용을 사람이 읽을 수 있게 일부 반환"""
    try:
        if ctype == b"zTXt":
            k, rest = payload.split(b"\0", 1)
            return k + b"=" + zlib.decompress(rest[1:])
        if ctype == b"iTXt":
            k, rest = payload.split(b"\0", 1)
            comp = rest[0]
            rest = rest[2:].split(b"\0", 2)[2]
            return k + b"=" + (zlib.decompress(rest) if comp else rest)
    except Exception:
        pass
    return payload


def process_png(data: bytes, keep_icc=True):
    if not data.startswith(PNG_SIG):
        raise ValueError("PNG 아님")
    out = bytearray(PNG_SIG)
    findings = []
    i = 8
    while i < len(data):
        length = struct.unpack(">I", data[i:i + 4])[0]
        ctype = data[i + 4:i + 8]
        payload = data[i + 8:i + 8 + length]
        chunk = data[i:i + 12 + length]
        i += 12 + length

        critical = ctype[0:1].isupper()
        if critical or ctype in PNG_KEEP:
            out += chunk
        elif ctype == b"iCCP" and keep_icc:
            findings.append((PNG_LABELS[ctype], length, [], False))
            out += chunk
        else:
            label = PNG_LABELS.get(ctype, f"보조 청크 {ctype.decode('latin1')}")
            findings.append((label, length, find_hints(_png_text(ctype, payload)), True))
        if ctype == b"IEND":
            break
    return bytes(out), findings


# --------------------------------------------------------------------------- WebP
def process_webp(data: bytes, keep_icc=True):
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("WebP 아님")
    findings = []
    chunks = []
    i = 12
    while i + 8 <= len(data):
        fourcc = data[i:i + 4]
        size = struct.unpack("<I", data[i + 4:i + 8])[0]
        payload = data[i + 8:i + 8 + size]
        i += 8 + size + (size & 1)
        chunks.append([fourcc, payload])

    kept = []
    for fourcc, payload in chunks:
        if fourcc in (b"EXIF", b"XMP ", b"C2PA"):
            label = {b"EXIF": "EXIF", b"XMP ": "XMP", b"C2PA": "C2PA"}[fourcc]
            findings.append((label, len(payload), find_hints(payload), True))
        elif fourcc == b"ICCP":
            findings.append(("ICC 색상 프로파일", len(payload), [], not keep_icc))
            if keep_icc:
                kept.append([fourcc, payload])
        elif fourcc in (b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ANIM", b"ANMF"):
            kept.append([fourcc, payload])
        else:
            findings.append((f"알 수 없는 청크 {fourcc.decode('latin1')}", len(payload), find_hints(payload), True))

    # VP8X 플래그 갱신 (EXIF 0x08, XMP 0x04, ICC 0x20)
    for c in kept:
        if c[0] == b"VP8X":
            flags = c[1][0] & ~0x0C
            if not keep_icc:
                flags &= ~0x20
            c[1] = bytes([flags]) + c[1][1:]

    body = bytearray(b"WEBP")
    for fourcc, payload in kept:
        body += fourcc + struct.pack("<I", len(payload)) + payload
        if len(payload) & 1:
            body += b"\0"
    return b"RIFF" + struct.pack("<I", len(body)) + bytes(body), findings


# --------------------------------------------------------------------------- 공통
def detect(data: bytes):
    if data[:2] == b"\xff\xd8":
        return process_jpeg
    if data.startswith(PNG_SIG):
        return process_png
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return process_webp
    return None


def iter_files(paths):
    for p in paths:
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                for f in sorted(files):
                    if os.path.splitext(f)[1].lower() in IMAGE_EXTS and "_clean" not in f:
                        yield os.path.join(root, f)
        else:
            yield p


def report(path, findings):
    removable = [f for f in findings if f[3]]
    ai = sorted({h for f in findings for h in f[2]})
    status = "⚠ AI 관련 흔적 있음" if ai else ("메타데이터 있음" if removable else "깨끗함")
    print(f"\n[{status}] {path}")
    for label, size, hints, drop in findings:
        mark = "제거" if drop else "유지"
        extra = f"  ← {', '.join(hints)}" if hints else ""
        print(f"   - {label:<22} {size:>8,} B  [{mark}]{extra}")


def main():
    ap = argparse.ArgumentParser(description="사진 메타데이터(EXIF/XMP/C2PA) 검사·제거")
    ap.add_argument("mode", choices=["scan", "clean"])
    ap.add_argument("paths", nargs="+", help="파일 또는 폴더")
    ap.add_argument("-o", "--outdir", help="결과 저장 폴더")
    ap.add_argument("--inplace", action="store_true", help="원본 파일 덮어쓰기")
    ap.add_argument("--drop-icc", action="store_true", help="ICC 색상 프로파일도 제거")
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    ok = fail = 0
    for path in iter_files(args.paths):
        try:
            with open(path, "rb") as f:
                data = f.read()
            fn = detect(data)
            if fn is None:
                print(f"\n[건너뜀] {path} (지원하지 않는 형식)")
                continue
            cleaned, findings = fn(data, keep_icc=not args.drop_icc)
            report(path, findings)
            if args.mode == "clean":
                if args.inplace:
                    dst = path
                elif args.outdir:
                    os.makedirs(args.outdir, exist_ok=True)
                    dst = os.path.join(args.outdir, os.path.basename(path))
                else:
                    stem, ext = os.path.splitext(path)
                    dst = f"{stem}_clean{ext}"
                with open(dst, "wb") as f:
                    f.write(cleaned)
                print(f"   → 저장: {dst}  ({len(data):,} B → {len(cleaned):,} B)")
            ok += 1
        except Exception as e:
            print(f"\n[오류] {path}: {e}")
            fail += 1
    print(f"\n완료: {ok}개 처리, {fail}개 실패")


if __name__ == "__main__":
    main()
