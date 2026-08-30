#!/usr/bin/env python3
"""
BRAZ-TESOL Open Badges (OB 2.0) — gerador de badges com hosted verification.

Comandos:
  python scripts/issue.py init <slug-do-evento> --name "Nome do badge" [--description "..."] [--criteria "..."]
      Cria a pasta badges/<slug>/ com o badge.json. Depois, faça upload da arte
      do evento como badges/<slug>/image.png (cada evento pode ter um design diferente).

  python scripts/issue.py issue <slug-do-evento> <arquivo.csv> [--date AAAA-MM-DD]
      Lê o CSV (colunas: name,email — opcionalmente issuedOn,evidence), gera:
        - assertions/<slug>/<id>.json   (credencial verificável, e-mail com hash+salt)
        - issued/<slug>/<id>.png        (PNG do evento com a credencial "baked")
        - claims/<slug>/<id>.html       (página pública de claim/compartilhamento)
        - out/<slug>-links.csv          (planilha p/ mala direta: nome, e-mail, link)

Depois de rodar, faça commit e push. As credenciais só se tornam verificáveis
quando os arquivos estiverem publicados no GitHub Pages (base_url do config.json).
"""

import argparse
import csv
import hashlib
import html
import json
import re
import struct
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
OB_CONTEXT = "https://w3id.org/openbadges/v2"


# ---------------------------------------------------------------- helpers

def load_config():
    if not CONFIG.exists():
        sys.exit("config.json não encontrado na raiz do projeto.")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    if "SEU-USUARIO" in cfg["base_url"]:
        print("⚠️  Aviso: base_url ainda é o valor de exemplo. Ajuste config.json antes do push final.")
    if "TROQUE-ESTE-SALT" in cfg["salt"]:
        print("⚠️  Aviso: defina um salt definitivo em config.json ANTES da primeira emissão "
              "(depois de emitir, não mude mais, ou as verificações de e-mail quebram).")
    cfg["base_url"] = cfg["base_url"].rstrip("/")
    return cfg


def slugify(text):
    text = re.sub(r"[^a-z0-9]+", "-", text.lower())
    return text.strip("-")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def hash_email(email, salt):
    digest = hashlib.sha256((email.strip().lower() + salt).encode("utf-8")).hexdigest()
    return f"sha256${digest}"


def recipient_id(email, badge_slug, salt):
    """ID curto, estável e não reversível por recipiente+badge."""
    return hashlib.sha256(f"{email.strip().lower()}|{badge_slug}|{salt}".encode()).hexdigest()[:12]


# ---------------------------------------------------------------- PNG baking

def bake_png(src: Path, dest: Path, assertion_url: str):
    """Insere a assertion no PNG via chunk iTXt 'openbadges' (spec OB 2.0)."""
    data = src.read_bytes()
    sig = b"\x89PNG\r\n\x1a\n"
    if not data.startswith(sig):
        sys.exit(f"{src} não é um PNG válido.")
    pos, chunks = len(sig), []
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        cdata = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        # descarta qualquer baking anterior
        if ctype == b"iTXt" and cdata.startswith(b"openbadges\x00"):
            continue
        chunks.append((ctype, cdata))

    itxt = b"openbadges\x00\x00\x00\x00\x00" + assertion_url.encode("utf-8")
    out = bytearray(sig)
    inserted = False
    for ctype, cdata in chunks:
        out += struct.pack(">I", len(cdata)) + ctype + cdata
        out += struct.pack(">I", zlib.crc32(ctype + cdata) & 0xFFFFFFFF)
        if ctype == b"IHDR" and not inserted:
            out += struct.pack(">I", len(itxt)) + b"iTXt" + itxt
            out += struct.pack(">I", zlib.crc32(b"iTXt" + itxt) & 0xFFFFFFFF)
            inserted = True
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(bytes(out))


# ---------------------------------------------------------------- comandos

def cmd_init(args, cfg):
    slug = slugify(args.slug)
    badge_dir = ROOT / "badges" / slug
    if (badge_dir / "badge.json").exists():
        sys.exit(f"badges/{slug}/badge.json já existe.")
    base = cfg["base_url"]
    badge = {
        "@context": OB_CONTEXT,
        "type": "BadgeClass",
        "id": f"{base}/badges/{slug}/badge.json",
        "name": args.name,
        "description": args.description or args.name,
        "image": f"{base}/badges/{slug}/image.png",
        "criteria": {"narrative": args.criteria or
                     f"Awarded for completing {args.name}."},
        "issuer": f"{base}/issuer.json",
        "tags": ["ELT", "CPD", "BRAZ-TESOL"]
    }
    write_json(badge_dir / "badge.json", badge)
    print(f"✅ Criado badges/{slug}/badge.json")
    print(f"➡️  Agora faça upload da arte do evento como badges/{slug}/image.png")
    print("    (PNG quadrado, recomendado 600×600 ou maior)")


def cmd_issue(args, cfg):
    slug = slugify(args.slug)
    base = cfg["base_url"]
    badge_dir = ROOT / "badges" / slug
    badge_file = badge_dir / "badge.json"
    image_file = badge_dir / "image.png"
    if not badge_file.exists():
        sys.exit(f"badges/{slug}/badge.json não existe. Rode primeiro: issue.py init {slug} --name \"...\"")
    if not image_file.exists():
        sys.exit(f"Falta a arte do evento: faça upload de badges/{slug}/image.png antes de emitir.")

    badge = json.loads(badge_file.read_text(encoding="utf-8"))
    template = (ROOT / "templates" / "claim.html").read_text(encoding="utf-8")
    default_date = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    csv_path = Path(args.csv)
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8-sig")))
    if not rows or "name" not in rows[0] or "email" not in rows[0]:
        sys.exit("O CSV precisa ter cabeçalho com as colunas: name,email (opcionais: issuedOn,evidence)")

    out_dir = ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    links_path = out_dir / f"{slug}-links.csv"
    issued = 0
    with links_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "email", "claim_url", "assertion_url", "baked_png_url"])
        for row in rows:
            name, email = row["name"].strip(), row["email"].strip()
            if not name or not email:
                continue
            rid = recipient_id(email, slug, cfg["salt"])
            issued_on = (row.get("issuedOn") or default_date).strip()
            assertion_url = f"{base}/assertions/{slug}/{rid}.json"
            claim_url = f"{base}/claims/{slug}/{rid}.html"
            baked_url = f"{base}/issued/{slug}/{rid}.png"

            assertion = {
                "@context": OB_CONTEXT,
                "type": "Assertion",
                "id": assertion_url,
                "recipient": {
                    "type": "email",
                    "hashed": True,
                    "salt": cfg["salt"],
                    "identity": hash_email(email, cfg["salt"])
                },
                "badge": badge["id"],
                "verification": {"type": "hosted"},
                "issuedOn": f"{issued_on}T12:00:00+00:00",
                "image": baked_url
            }
            if row.get("evidence"):
                assertion["evidence"] = row["evidence"].strip()
            write_json(ROOT / "assertions" / slug / f"{rid}.json", assertion)

            bake_png(image_file, ROOT / "issued" / slug / f"{rid}.png", assertion_url)

            issue_dt = datetime.strptime(issued_on, "%Y-%m-%d")
            page = template
            for key, val in {
                "{{RECIPIENT_NAME}}": html.escape(name),
                "{{BADGE_NAME}}": html.escape(badge["name"]),
                "{{BADGE_DESCRIPTION}}": html.escape(badge.get("description", "")),
                "{{CRITERIA}}": html.escape(badge.get("criteria", {}).get("narrative", "")),
                "{{ISSUER_NAME}}": html.escape(cfg["issuer"]["name"]),
                "{{ISSUER_URL}}": cfg["issuer"]["url"],
                "{{ISSUED_ON}}": issue_dt.strftime("%d/%m/%Y"),
                "{{ISSUE_YEAR}}": str(issue_dt.year),
                "{{ISSUE_MONTH}}": str(issue_dt.month),
                "{{BADGE_IMAGE}}": f"{base}/badges/{slug}/image.png",
                "{{BAKED_PNG}}": baked_url,
                "{{ASSERTION_URL}}": assertion_url,
                "{{CLAIM_URL}}": claim_url,
                "{{ASSERTION_ID_SHORT}}": rid,
                "{{ACCENT}}": cfg.get("accent_color", "#00695C"),
            }.items():
                page = page.replace(key, val)
            claim_path = ROOT / "claims" / slug / f"{rid}.html"
            claim_path.parent.mkdir(parents=True, exist_ok=True)
            claim_path.write_text(page, encoding="utf-8")
            writer.writerow([name, email, claim_url, assertion_url, baked_url])
            issued += 1

    print(f"✅ {issued} badge(s) emitido(s) para '{badge['name']}'")
    print(f"📄 Links para mala direta: out/{slug}-links.csv")
    print("➡️  Agora: git add -A && git commit -m 'issue badges' && git push")
    print("    As credenciais ficam verificáveis assim que o Pages publicar.")


def cmd_issuer(args, cfg):
    base = cfg["base_url"]
    issuer = {
        "@context": OB_CONTEXT,
        "type": "Issuer",
        "id": f"{base}/issuer.json",
        "name": cfg["issuer"]["name"],
        "url": cfg["issuer"]["url"],
        "email": cfg["issuer"]["email"],
        "description": cfg["issuer"].get("description", "")
    }
    write_json(ROOT / "issuer.json", issuer)
    print("✅ issuer.json gerado/atualizado a partir do config.json")


def main():
    parser = argparse.ArgumentParser(description="Gerador de Open Badges BRAZ-TESOL")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="cria um novo badge class (um por evento)")
    p_init.add_argument("slug")
    p_init.add_argument("--name", required=True)
    p_init.add_argument("--description", default="")
    p_init.add_argument("--criteria", default="")

    p_issue = sub.add_parser("issue", help="emite badges a partir de um CSV")
    p_issue.add_argument("slug")
    p_issue.add_argument("csv")
    p_issue.add_argument("--date", help="data padrão de emissão (AAAA-MM-DD)")

    sub.add_parser("issuer", help="(re)gera o issuer.json a partir do config.json")

    args = parser.parse_args()
    cfg = load_config()
    {"init": cmd_init, "issue": cmd_issue, "issuer": cmd_issuer}[args.cmd](args, cfg)


if __name__ == "__main__":
    main()
