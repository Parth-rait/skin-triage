#!/bin/bash
#SBATCH --job-name=verify_raw
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=01:00:00
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err
#
# Integrity check for the staged raw data. A CPU Slurm job, per registry/decisions/2026-12-20-03.
#   1. Re-hashes every entry of the checksum file and compares it (PASS/FAIL per line).
#      The isic_api lines are sha256 of the concatenated page_*.json files, in page order.
#      The padufes20/metadata.csv line is the member inside the PAD-UFES-20 zip.
#   2. Zip-tests the top-level archives, and the nested PAD-UFES-20 image zips in memory.
#   3. Breaks down the entries of the MILK10k and ISIC 2019 zips (directories, extensions, samples).
#   4. Counts copyright_license values in the ISIC Archive JSON for collections 65 and 425.
# Nothing is extracted or written under the raw tree.
#
# Setup: copy the checksum file to the job's directory before submitting:
#   cp registry/checksums/raw_archives.sha256 "$HOME/skin-triage-run/data/raw_archives.sha256"
# The job reads $CHK, which defaults to that path.

set -u

RAW="/scratch/${USER}/triage/raw"
CHK="${CHK:-$HOME/skin-triage-run/data/raw_archives.sha256}"

module load python >/dev/null 2>&1 || true

python3 - "${RAW}" "${CHK}" <<'EOF'
import collections, glob, hashlib, io, json, os, re, sys, zipfile

raw, chk = sys.argv[1], sys.argv[2]
status = 0


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


print("== 1. checksum file vs re-hashed files")
passes = fails = 0
for line in open(chk):
    line = line.rstrip("\n")
    if not line or line.startswith("#"):
        continue
    expected, rest = line.split("  ", 1)
    name = re.sub(r" \(.*$", "", rest)
    if name.startswith("isic_api/collection_"):
        d = os.path.join(raw, name)
        h = hashlib.sha256()
        pages = sorted(glob.glob(os.path.join(d, "page_*.json")))
        for f in pages:
            h.update(open(f, "rb").read())
        got = h.hexdigest()
        extra = " (%d pages)" % len(pages)
    elif name == "padufes20/metadata.csv":
        z = zipfile.ZipFile(os.path.join(raw, "padufes20/zr7vgbcyr2-1.zip"))
        got = hashlib.sha256(z.read("metadata.csv")).hexdigest()
        extra = ""
    else:
        p = os.path.join(raw, name)
        got = sha_file(p) if os.path.exists(p) else "MISSING"
        extra = ""
    ok = got == expected
    passes += ok
    fails += (not ok)
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, extra) + ("" if ok else " got=%s" % got))
print("CHECKSUM_RESULT pass=%d fail=%d" % (passes, fails))
if fails:
    status = 1

print("== 2. zip tests")
for rel in ["isic2019/ISIC_2019_Training_Input.zip",
            "milk10k/MILK10k_Training_Input.zip",
            "milk10k/MILK10k_Test_Input.zip",
            "padufes20/zr7vgbcyr2-1.zip"]:
    z = zipfile.ZipFile(os.path.join(raw, rel))
    bad = z.testzip()
    print("ZIP_TEST %s testzip=%s" % (rel, bad))
    if bad is not None:
        status = 1
    if rel.startswith("padufes20"):
        for m in sorted(n for n in z.namelist() if n.startswith("images/") and n.endswith(".zip")):
            inner = zipfile.ZipFile(io.BytesIO(z.read(m)))
            ib = inner.testzip()
            pngs = sum(n.lower().endswith(".png") for n in inner.namelist())
            print("ZIP_TEST nested %s testzip=%s png=%d" % (m, ib, pngs))
            if ib is not None:
                status = 1

print("== 3. zip entry breakdown")
for rel in ["isic2019/ISIC_2019_Training_Input.zip",
            "milk10k/MILK10k_Training_Input.zip",
            "milk10k/MILK10k_Test_Input.zip"]:
    names = zipfile.ZipFile(os.path.join(raw, rel)).namelist()
    dirs = [n for n in names if n.endswith("/")]
    files = [n for n in names if not n.endswith("/")]
    ext = collections.Counter(os.path.splitext(n)[1].lower() or "(none)" for n in files)
    top = collections.Counter((n.split("/")[0] if "/" in n else "(root)") for n in files)
    print("ENTRIES %s total=%d dirs=%d files=%d" % (rel, len(names), len(dirs), len(files)))
    print("  ext=%s" % dict(ext.most_common()))
    print("  top-level=%s" % dict(top.most_common()))
    non_img = [n for n in files if os.path.splitext(n)[1].lower() not in (".jpg", ".jpeg")]
    print("  non-jpg files=%d sample=%s" % (len(non_img), non_img[:6]))

print("== 4. ISIC Archive licence counts (per image, from the collection JSON)")
for cid in (65, 425):
    lic = collections.Counter()
    for f in sorted(glob.glob(os.path.join(raw, "isic_api/collection_%d" % cid, "page_*.json"))):
        for r in json.load(open(f))["results"]:
            lic[r.get("copyright_license")] += 1
    print("LICENCE collection_%d %s total=%d" % (cid, dict(lic), sum(lic.values())))

print("VERIFY_STATUS", "PASS" if status == 0 else "FAIL")
sys.exit(status)
EOF
RC=$?
echo "python exit ${RC}"
exit ${RC}
