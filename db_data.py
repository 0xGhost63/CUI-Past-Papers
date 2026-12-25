"""
Shared relational dataset builder and T-SQL/CSV serializer for
COMSATS Past Papers Vault (MS SQL Server compatible).
Pure Python standard library only. Zero emojis. Zero em dashes.
"""

import csv
import datetime
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

DB_NAME = "COMSATS_Papers_Vault_DB"

CAMPUS_METADATA = {
    "CUI Lahore": ("LHR", "Lahore", "Punjab", "Punjab", "https://lahore.comsats.edu.pk", 1),
    "CUI Islamabad": ("ISB", "Islamabad", "Islamabad Capital Territory", "Federal", "https://islamabad.comsats.edu.pk", 1),
    "CUI Wah": ("WAH", "Wah Cantt", "Punjab", "Punjab", "https://wah.comsats.edu.pk", 1),
    "CUI Attock": ("ATK", "Attock", "Punjab", "Punjab", "https://attock.comsats.edu.pk", 1),
    "CUI Sahiwal": ("SWL", "Sahiwal", "Punjab", "Punjab", "https://sahiwal.comsats.edu.pk", 1),
    "CUI Vehari": ("VHR", "Vehari", "Punjab", "Punjab", "https://vehari.comsats.edu.pk", 1),
    "CUI Abbottabad": ("ATD", "Abbottabad", "Khyber Pakhtunkhwa", "KPK", "https://abbottabad.comsats.edu.pk", 1),
    "Unknown": ("UNK", "Unknown", "Unknown", "Unknown", None, 0),
}

DEPARTMENT_METADATA = {
    "ACC": ("Accounting & Finance", "Faculty of Business Administration", "Dr. Tariq Mehmood", "Block-B 204"),
    "ARC": ("Architecture", "Faculty of Architecture & Design", "Ar. Salman Haider", "Studio-A 101"),
    "BIO": ("Biosciences", "Faculty of Sciences", "Dr. Ayesha Farooq", "Bio-Wing 112"),
    "BSC": ("Basic Sciences", "Faculty of Sciences", "Dr. Kamran Siddiqui", "Science-C 105"),
    "CEE": ("Civil Engineering", "Faculty of Engineering", "Dr. Bilal Anwar", "Civil-Block 210"),
    "CHE": ("Chemical Engineering", "Faculty of Engineering", "Dr. Nadia Rashid", "Chem-Block 108"),
    "CPE": ("Computer Engineering", "Faculty of Engineering", "Dr. Usman Ghani", "Engg-B 305"),
    "CSC": ("Computer Science", "Faculty of Information Sciences & Technology", "Dr. Farhan Ahmed", "CS-Block 201"),
    "CSE": ("Software Engineering", "Faculty of Information Sciences & Technology", "Dr. Sanaullah Khan", "CS-Block 304"),
    "ECO": ("Economics", "Faculty of Business Administration", "Dr. Humaira Javed", "Econ-Wing 109"),
    "EEE": ("Electrical & Computer Engineering", "Faculty of Engineering", "Dr. Kashif Nisar", "EE-Block 202"),
    "ENV": ("Environmental Sciences", "Faculty of Sciences", "Dr. Zeeshan Malik", "Env-Lab 103"),
    "EPE": ("Electrical Power Engineering", "Faculty of Engineering", "Dr. Waqas Ali", "Power-Block 215"),
    "FIN": ("Finance", "Faculty of Business Administration", "Dr. Imran Qureshi", "Mgmt-B 118"),
    "FSN": ("Food Science & Nutrition", "Faculty of Sciences", "Dr. Rabia Iqbal", "FSN-Lab 102"),
    "HUM": ("Humanities", "Faculty of Business Administration", "Dr. Sadia Batool", "Hum-Wing 104"),
    "LAW": ("Law", "Faculty of Business Administration", "Dr. Adeel Raza", "Law-Room 107"),
    "MEE": ("Mechanical Engineering", "Faculty of Engineering", "Dr. Asif Nawaz", "Mech-Block 201"),
    "MGT": ("Management Sciences", "Faculty of Business Administration", "Dr. Faisal Mahmood", "Mgmt-A 205"),
    "MKT": ("Marketing", "Faculty of Business Administration", "Dr. Hina Tariq", "Mgmt-B 212"),
    "MTH": ("Mathematics", "Faculty of Sciences", "Dr. Shahid Hussain", "Math-Block 106"),
    "PHM": ("Pharmacy", "Faculty of Sciences", "Dr. Mehwish Aziz", "Pharm-Block 114"),
    "PHY": ("Physics", "Faculty of Sciences", "Dr. Naeem Akhtar", "Physics-Block 110"),
    "PSY": ("Psychology", "Faculty of Business Administration", "Dr. Amna Khalid", "Hum-Wing 209"),
    "SED": ("Software Engineering & Design", "Faculty of Information Sciences & Technology", "Dr. Danish Raza", "CS-Block 312"),
    "STA": ("Statistics", "Faculty of Sciences", "Dr. Rizwan Ullah", "Stat-Room 108"),
}

EXAM_TYPE_METADATA = {
    ("1st Sessional", "Theory"): (10.00, 60, 15, "First theory sessional assessment covering initial syllabus units."),
    ("2nd Sessional", "Theory"): (15.00, 60, 15, "Second theory sessional assessment covering mid-semester units."),
    ("Mid Term", "Theory"): (25.00, 90, 25, "Mid-semester written theory examination."),
    ("Mid Term", "Lab"): (25.00, 120, 25, "Mid-semester practical laboratory examination."),
    ("Final Term", "Theory"): (50.00, 180, 50, "Comprehensive end-of-semester written theory examination."),
    ("Final Term", "Lab"): (50.00, 180, 50, "Comprehensive end-of-semester practical laboratory examination."),
}

CURATED_PREREQUISITES = {
    "CSC211": "CSC103",
    "CSC241": "CSC103",
    "CSC291": "CSC241",
    "CSC301": "CSC211",
    "CSC322": "CSC211",
    "CSC336": "CSC270",
    "CSC354": "CSC291",
    "CSC371": "CSC270",
    "CSC462": "CSC301",
    "CSE291": "CSC241",
    "CSE303": "CSE291",
    "CSE354": "CSE291",
    "MTH242": "MTH104",
    "MTH262": "MTH104",
    "EEE222": "EEE121",
    "EEE241": "EEE121",
    "ACC301": "ACC300",
}

SAMPLE_USERS = [
    ("sannan.admin", "Sannan Tariq", "sannan.admin@example.edu.pk", "admin", "CUI Lahore", 1, "2025-06-15 09:00:00"),
    ("ayesha.editor", "Ayesha Noor", "ayesha.editor@example.edu.pk", "editor", "CUI Islamabad", 1, "2025-06-16 10:15:00"),
    ("hamza.editor", "Hamza Ali", "hamza.editor@example.edu.pk", "editor", "CUI Lahore", 1, "2025-06-18 11:30:00"),
    ("zainab.std", "Zainab Fatima", "zainab.std@example.edu.pk", "student", "CUI Lahore", 1, "2025-07-01 08:45:00"),
    ("bilal.std", "Bilal Raza", "bilal.std@example.edu.pk", "student", "CUI Islamabad", 1, "2025-07-03 14:20:00"),
    ("usman.std", "Usman Farooq", "usman.std@example.edu.pk", "student", "CUI Wah", 1, "2025-07-05 16:05:00"),
    ("hira.std", "Hira Mahmood", "hira.std@example.edu.pk", "student", "CUI Attock", 1, "2025-07-09 12:10:00"),
    ("saad.std", "Saad Qureshi", "saad.std@example.edu.pk", "student", "CUI Sahiwal", 1, "2025-07-11 09:50:00"),
    ("mariam.std", "Mariam Zahid", "mariam.std@example.edu.pk", "student", "CUI Vehari", 1, "2025-07-14 15:40:00"),
    ("daniyal.std", "Daniyal Sheikh", "daniyal.std@example.edu.pk", "student", "CUI Lahore", 1, "2025-08-01 10:00:00"),
    ("iqra.viewer", "Iqra Shah", "iqra.viewer@example.edu.pk", "viewer", "CUI Islamabad", 1, "2025-08-04 11:25:00"),
    ("omer.viewer", "Omer Javed", "omer.viewer@example.edu.pk", "viewer", "CUI Wah", 1, "2025-08-08 13:15:00"),
    ("nida.std", "Nida Akhtar", "nida.std@example.edu.pk", "student", "CUI Abbottabad", 1, "2025-08-12 09:30:00"),
    ("talha.inactive", "Talha Siddiqui", "talha.inactive@example.edu.pk", "student", "CUI Lahore", 0, "2025-08-15 17:00:00"),
    ("farah.inactive", "Farah Gillani", "farah.inactive@example.edu.pk", "viewer", "CUI Sahiwal", 0, "2025-08-20 18:10:00"),
    ("guest.archive", "Archive Guest", "guest.archive@example.edu.pk", "viewer", "Unknown", 1, "2025-09-01 08:00:00"),
]

TABLE_ORDER = [
    "campuses",
    "departments",
    "courses",
    "instructors",
    "academic_batches",
    "exam_types",
    "papers",
    "paper_files",
    "users",
    "download_logs",
]

TABLE_META = {
    "campuses": {
        "pk": "campus_id",
        "identity": True,
        "provenance": "real+derived",
        "columns": ["campus_id", "campus_code", "campus_name", "city", "province", "region", "website_url", "is_active"],
    },
    "departments": {
        "pk": "dept_id",
        "identity": True,
        "provenance": "derived+sample",
        "columns": ["dept_id", "dept_code", "dept_name", "faculty_name", "primary_campus_id", "head_name", "office_room", "created_at"],
    },
    "courses": {
        "pk": "course_id",
        "identity": True,
        "provenance": "real+derived",
        "columns": ["course_id", "course_code", "course_title", "acronym", "dept_id", "credit_hours", "course_level", "prerequisite_course_id"],
    },
    "instructors": {
        "pk": "instructor_id",
        "identity": True,
        "provenance": "real+derived+sample",
        "columns": ["instructor_id", "honorific", "full_name", "clean_name", "primary_campus_id", "dept_id", "designation", "email", "supervisor_id"],
    },
    "academic_batches": {
        "pk": "batch_id",
        "identity": True,
        "provenance": "real+derived",
        "columns": ["batch_id", "batch_code", "term_name", "academic_year", "term_order", "start_date", "end_date", "is_current"],
    },
    "exam_types": {
        "pk": "exam_type_id",
        "identity": True,
        "provenance": "real+sample",
        "columns": ["exam_type_id", "exam_type", "exam_category", "display_label", "weightage_pct", "duration_mins", "total_marks", "description"],
    },
    "papers": {
        "pk": "paper_id",
        "identity": False,
        "provenance": "real",
        "columns": ["paper_id", "course_id", "instructor_id", "campus_id", "batch_id", "exam_type_id", "variant", "paper_title", "uploaded_at", "availability_status", "source_system"],
    },
    "paper_files": {
        "pk": "file_id",
        "identity": True,
        "provenance": "derived+live_cache",
        "columns": [
            "file_id", "paper_id", "file_name", "storage_path",
            "view_url", "download_url",
            "gdrive_file_id", "gdrive_view_url", "gdrive_download_url",
            "mime_type", "file_size_bytes", "checksum_sha256",
            "watermark_stripped", "cached_at",
        ],
    },
    "users": {
        "pk": "user_id",
        "identity": True,
        "provenance": "sample",
        "columns": ["user_id", "username", "full_name", "email", "role_name", "campus_id", "is_active", "created_at"],
    },
    "download_logs": {
        "pk": "log_id",
        "identity": True,
        "provenance": "sample",
        "columns": ["log_id", "paper_id", "user_id", "action_type", "export_format", "status", "client_ip", "logged_at"],
    },
}

_DATASET_CACHE = {"key": None, "data": None}


def normalize_campus_name(raw: str) -> str:
    val = re.sub(r"\s+", " ", (raw or "").strip())
    if not val or val.lower() == "unknown":
        return "Unknown"
    if val.lower() in ("cui vehaari", "cui vehari"):
        return "CUI Vehari"
    return val


def normalize_batch_code(raw: str) -> str:
    val = re.sub(r"\s+", "", (raw or "").strip()).upper()
    if not val or val == "UNKNOWN":
        return "Unknown"
    return val


def extract_dept_code(course_code: str) -> str:
    m = re.match(r"([A-Za-z]+)", (course_code or "").strip())
    return m.group(1).upper() if m else "GEN"


def infer_course_level(course_code: str) -> str:
    m = re.search(r"(\d)", course_code or "")
    if not m:
        return "Intermediate"
    digit = int(m.group(1))
    if digit <= 1:
        return "Introductory"
    if digit == 2:
        return "Intermediate"
    if digit == 3:
        return "Advanced"
    return "Graduate"


def infer_credit_hours(course_code: str, course_title: str) -> int:
    title_l = (course_title or "").lower()
    if "lab" in title_l:
        return 1
    if any(k in title_l for k in ("calculus", "programming", "data structure", "database", "physics", "circuit")):
        return 4
    return 3


def split_honorific_and_name(full_name: str, honorifics: list[str]) -> tuple[str | None, str]:
    parts = (full_name or "").strip().split()
    found = []
    hon_set = {h.lower() for h in honorifics}
    while parts and parts[0].lower() in hon_set:
        found.append(parts.pop(0))
    honorific = " ".join(found) if found else None
    clean = " ".join(parts).strip() or (full_name or "").strip()
    return honorific, clean


def infer_designation(honorific: str | None) -> str:
    h = (honorific or "").lower()
    if "prof" in h:
        return "Professor"
    if "dr" in h:
        return "Assistant Professor"
    if "engr" in h:
        return "Lab Engineer"
    return "Lecturer"


def make_email_slug(clean_name: str, idx: int, seen_emails: set[str]) -> str:
    slug = re.sub(r"[^a-z0-9]+", ".", clean_name.lower()).strip(".")
    if not slug:
        slug = f"instructor.{idx}"
    candidate = f"{slug}@example.edu.pk"
    if candidate in seen_emails:
        candidate = f"{slug}.{idx}@example.edu.pk"
    seen_emails.add(candidate)
    return candidate


def extract_gdrive_urls(raw_link: str) -> tuple[str | None, str | None, str | None]:
    """Convert a Google Drive file ID or URL into (file_id, view_url, download_url)."""
    val = (raw_link or "").strip()
    if not val:
        return None, None, None
    if val.startswith(("http://", "https://")):
        m = re.search(r"/d/([A-Za-z0-9_-]+)", val) or re.search(r"[?&]id=([A-Za-z0-9_-]+)", val)
        if m:
            fid = m.group(1)
            return (
                fid,
                f"https://drive.google.com/file/d/{fid}/view",
                f"https://drive.google.com/uc?export=download&id={fid}",
            )
        return None, val, val
    return (
        val,
        f"https://drive.google.com/file/d/{val}/view",
        f"https://drive.google.com/uc?export=download&id={val}",
    )


def parse_batch_details(batch_code: str) -> tuple[str, int | None, int, str | None, str | None]:
    if batch_code == "Unknown":
        return "Unknown", None, 0, None, None
    m = re.match(r"^(SP|FA|SU)(\d{2})$", batch_code)
    if not m:
        return "Unknown", None, 0, None, None
    prefix, yy = m.group(1), int(m.group(2))
    year = 2000 + yy
    if prefix == "SP":
        return "Spring", year, 1, f"{year}-02-01", f"{year}-06-30"
    if prefix == "SU":
        return "Summer", year, 2, f"{year}-07-01", f"{year}-08-25"
    return "Fall", year, 3, f"{year}-09-01", f"{year + 1}-01-31"


def build_normalized_dataset(
    papers_raw: list[dict],
    pdf_cache_dir: Path,
    honorifics: list[str],
    safe_name_fn,
    build_filename_fn,
) -> dict:
    """Transform raw papers cache into 10 normalized MS SQL Server tables."""
    # 1. Campuses
    campus_names = {normalize_campus_name(p.get("campus") or "") for p in papers_raw}
    campus_names.update(CAMPUS_METADATA.keys())
    sorted_campuses = sorted(campus_names, key=lambda x: (x == "Unknown", x))

    campuses_rows = []
    campus_id_by_name = {}
    for idx, cname in enumerate(sorted_campuses, start=1):
        meta = CAMPUS_METADATA.get(cname)
        if meta:
            code, city, prov, region, url, active = meta
        else:
            short = re.sub(r"[^A-Z]", "", cname.upper().replace("CUI", ""))[:3] or f"C{idx:02d}"
            code, city, prov, region, url, active = (short, cname.replace("CUI ", ""), "Unknown", "Unknown", None, 1)
        campuses_rows.append({
            "campus_id": idx,
            "campus_code": code,
            "campus_name": cname,
            "city": city,
            "province": prov,
            "region": region,
            "website_url": url,
            "is_active": active,
        })
        campus_id_by_name[cname] = idx

    # Tally campus/dept frequencies for derived primary FKs
    dept_campus_counts = defaultdict(Counter)
    inst_campus_counts = defaultdict(Counter)
    inst_dept_counts = defaultdict(Counter)

    for p in papers_raw:
        cname = normalize_campus_name(p.get("campus") or "")
        dcode = extract_dept_code(p.get("course_code") or "")
        tname = re.sub(r"\s+", " ", (p.get("teacher_name") or "").strip()) or "Unknown Instructor"
        dept_campus_counts[dcode][cname] += 1
        inst_campus_counts[tname][cname] += 1
        inst_dept_counts[tname][dcode] += 1

    # 2. Departments
    dept_codes = {extract_dept_code(p.get("course_code") or "") for p in papers_raw}
    dept_codes.update(DEPARTMENT_METADATA.keys())
    sorted_depts = sorted(dept_codes)

    departments_rows = []
    dept_id_by_code = {}
    for idx, dcode in enumerate(sorted_depts, start=1):
        dname, fac, head, office = DEPARTMENT_METADATA.get(
            dcode,
            (f"Department of {dcode}", "Faculty of General Studies", "Dr. Department Head", f"Room-{dcode} 101"),
        )
        if dcode == "ARC":
            primary_cname = "CUI Abbottabad"
        elif dept_campus_counts[dcode]:
            primary_cname = sorted(
                dept_campus_counts[dcode].items(),
                key=lambda kv: (-kv[1], kv[0]),
            )[0][0]
        else:
            primary_cname = "CUI Lahore"

        departments_rows.append({
            "dept_id": idx,
            "dept_code": dcode,
            "dept_name": dname,
            "faculty_name": fac,
            "primary_campus_id": campus_id_by_name[primary_cname],
            "head_name": head,
            "office_room": office,
            "created_at": "2025-06-01 09:00:00",
        })
        dept_id_by_code[dcode] = idx

    # 3. Courses
    course_info = {}
    for p in papers_raw:
        ccode = (p.get("course_code") or "").strip().upper()
        if not ccode:
            continue
        if ccode not in course_info:
            course_info[ccode] = {
                "course_code": ccode,
                "course_title": (p.get("course_title") or ccode).strip(),
                "acronym": (p.get("acronym") or ccode).strip(),
            }
    # Add 1 unmatched sample course for LEFT/RIGHT/FULL OUTER JOIN demonstration
    if "ARC101" not in course_info:
        course_info["ARC101"] = {
            "course_code": "ARC101",
            "course_title": "Architectural Design Studio I",
            "acronym": "ADSI",
        }

    courses_rows = []
    course_id_by_code = {}
    for idx, ccode in enumerate(sorted(course_info.keys()), start=1):
        info = course_info[ccode]
        dcode = extract_dept_code(ccode)
        courses_rows.append({
            "course_id": idx,
            "course_code": ccode,
            "course_title": info["course_title"],
            "acronym": info["acronym"],
            "dept_id": dept_id_by_code[dcode],
            "credit_hours": infer_credit_hours(ccode, info["course_title"]),
            "course_level": infer_course_level(ccode),
            "prerequisite_course_id": None,
        })
        course_id_by_code[ccode] = idx

    for row in courses_rows:
        prereq_code = CURATED_PREREQUISITES.get(row["course_code"])
        if prereq_code and prereq_code in course_id_by_code:
            pid = course_id_by_code[prereq_code]
            if pid != row["course_id"]:
                row["prerequisite_course_id"] = pid

    # 4. Instructors
    teacher_names = {
        re.sub(r"\s+", " ", (p.get("teacher_name") or "").strip()) or "Unknown Instructor"
        for p in papers_raw
    }
    instructors_rows = []
    instructor_id_by_name = {}
    seen_emails = set()

    for idx, tname in enumerate(sorted(teacher_names), start=1):
        honorific, clean = split_honorific_and_name(tname, honorifics)
        top_campus = sorted(inst_campus_counts[tname].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        top_dept = sorted(inst_dept_counts[tname].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        instructors_rows.append({
            "instructor_id": idx,
            "honorific": honorific,
            "full_name": tname,
            "clean_name": clean,
            "primary_campus_id": campus_id_by_name[top_campus],
            "dept_id": dept_id_by_code[top_dept],
            "designation": infer_designation(honorific),
            "email": make_email_slug(clean, idx, seen_emails),
            "supervisor_id": None,
        })
        instructor_id_by_name[tname] = idx

    # Assign deterministic department supervisors (preferring Dr./Prof. in same dept)
    by_dept = defaultdict(list)
    for row in instructors_rows:
        by_dept[row["dept_id"]].append(row)
    for did, members in by_dept.items():
        if len(members) < 2:
            continue
        senior = sorted(
            members,
            key=lambda m: (0 if (m["honorific"] and "dr" in m["honorific"].lower()) else 1, m["instructor_id"]),
        )[0]
        for m in members:
            if m["instructor_id"] != senior["instructor_id"]:
                m["supervisor_id"] = senior["instructor_id"]

    # 5. Academic Batches
    batch_codes = {normalize_batch_code(p.get("batch") or "") for p in papers_raw}
    batch_codes.add("Unknown")

    def batch_sort_key(code: str):
        _, yr, tord, _, _ = parse_batch_details(code)
        return (1 if yr is None else 0, yr or 9999, tord, code)

    sorted_batches = sorted(batch_codes, key=batch_sort_key)
    known_batches = [b for b in sorted_batches if b != "Unknown"]
    latest_batch = known_batches[-1] if known_batches else None

    academic_batches_rows = []
    batch_id_by_code = {}
    for idx, bcode in enumerate(sorted_batches, start=1):
        term_name, yr, tord, sdate, edate = parse_batch_details(bcode)
        academic_batches_rows.append({
            "batch_id": idx,
            "batch_code": bcode,
            "term_name": term_name,
            "academic_year": yr,
            "term_order": tord,
            "start_date": sdate,
            "end_date": edate,
            "is_current": 1 if bcode == latest_batch else 0,
        })
        batch_id_by_code[bcode] = idx

    # 6. Exam Types
    exam_pairs = {
        ((p.get("exam_type") or "Mid Term").strip(), (p.get("exam_category") or "Theory").strip())
        for p in papers_raw
    }
    exam_types_rows = []
    exam_type_id_by_pair = {}
    for idx, pair in enumerate(sorted(exam_pairs), start=1):
        etype, ecat = pair
        weight, dur, marks, desc = EXAM_TYPE_METADATA.get(
            pair,
            (25.00, 90, 25, f"{etype} {ecat} examination."),
        )
        exam_types_rows.append({
            "exam_type_id": idx,
            "exam_type": etype,
            "exam_category": ecat,
            "display_label": f"{etype} ({ecat})",
            "weightage_pct": weight,
            "duration_mins": dur,
            "total_marks": marks,
            "description": desc,
        })
        exam_type_id_by_pair[pair] = idx

    # 7 & 8. Papers & Paper Files
    papers_rows = []
    paper_files_rows = []
    sorted_papers = sorted(papers_raw, key=lambda p: int(p["id"]))
    for fidx, p in enumerate(sorted_papers, start=1):
        pid = int(p["id"])
        ccode = (p.get("course_code") or "").strip().upper()
        tname = re.sub(r"\s+", " ", (p.get("teacher_name") or "").strip()) or "Unknown Instructor"
        cname = normalize_campus_name(p.get("campus") or "")
        bcode = normalize_batch_code(p.get("batch") or "")
        epair = ((p.get("exam_type") or "Mid Term").strip(), (p.get("exam_category") or "Theory").strip())
        variant = (p.get("variant") or "01").strip().zfill(2)
        title = (p.get("course_title") or ccode).strip()
        uploaded_at = (p.get("uploaded_at") or "2025-06-15 00:00:00").strip()

        paper_title = f"{ccode} - {title} ({bcode} {epair[0]} Var {variant})"
        papers_rows.append({
            "paper_id": pid,
            "course_id": course_id_by_code[ccode],
            "instructor_id": instructor_id_by_name[tname],
            "campus_id": campus_id_by_name[cname],
            "batch_id": batch_id_by_code[bcode],
            "exam_type_id": exam_type_id_by_pair[epair],
            "variant": variant,
            "paper_title": paper_title,
            "uploaded_at": uploaded_at,
            "availability_status": "Available",
            "source_system": "CUI Archive Cache",
        })

        fname = build_filename_fn(p)
        course_folder = safe_name_fn(title)
        teacher_folder = safe_name_fn(tname)
        storage_path = f"Past_Papers/{course_folder}/{teacher_folder}/{fname}"

        cache_pdf = pdf_cache_dir / f"{pid}.pdf"
        file_size = None
        checksum = None
        wm_stripped = 0
        cached_at = None
        if cache_pdf.exists() and cache_pdf.is_file():
            try:
                raw_pdf = cache_pdf.read_bytes()
                file_size = len(raw_pdf)
                checksum = hashlib.sha256(raw_pdf).hexdigest()
                wm_stripped = 1
                mtime = datetime.datetime.fromtimestamp(cache_pdf.stat().st_mtime, tz=datetime.timezone.utc)
                cached_at = mtime.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                pass

        gdrive_id, gdrive_view, gdrive_dl = extract_gdrive_urls(p.get("link") or "")
        paper_files_rows.append({
            "file_id": fidx,
            "paper_id": pid,
            "file_name": fname,
            "storage_path": storage_path,
            "view_url": f"/api/view/{pid}",
            "download_url": f"/api/download-paper/{pid}",
            "gdrive_file_id": gdrive_id,
            "gdrive_view_url": gdrive_view,
            "gdrive_download_url": gdrive_dl,
            "mime_type": "application/pdf",
            "file_size_bytes": file_size,
            "checksum_sha256": checksum,
            "watermark_stripped": wm_stripped,
            "cached_at": cached_at,
        })

    # 9. Users (leave last 3 users with 0 logs for LEFT/FULL OUTER JOIN demos)
    users_rows = []
    for idx, (uname, fname, email, role, cname, active, created) in enumerate(SAMPLE_USERS, start=1):
        users_rows.append({
            "user_id": idx,
            "username": uname,
            "full_name": fname,
            "email": email,
            "role_name": role,
            "campus_id": campus_id_by_name[cname],
            "is_active": active,
            "created_at": created,
        })

    # 10. Download Logs (deterministic sample, includes NULL paper_id & NULL user_id rows)
    active_user_ids = [u["user_id"] for u in users_rows[:13]]
    sample_paper_ids = [p["paper_id"] for p in papers_rows[::15]]  # evenly distributed ~79 papers
    actions = ["VIEW", "DOWNLOAD", "ZIP_EXPORT"]
    formats = {"VIEW": "PDF", "DOWNLOAD": "PDF", "ZIP_EXPORT": "ZIP"}
    statuses = ["SUCCESS", "SUCCESS", "SUCCESS", "SUCCESS", "FAILED", "RATE_LIMITED"]
    ips = ["192.0.2.10", "192.0.2.42", "198.51.100.17", "198.51.100.88", "203.0.113.5", "203.0.113.99"]

    download_logs_rows = []
    base_dt = datetime.datetime(2025, 7, 15, 9, 10, 0)
    for idx in range(1, 81):
        if idx in (77, 78):
            # Legacy deleted paper log (paper_id IS NULL) for RIGHT / FULL OUTER JOIN demo
            pid = None
        else:
            pid = sample_paper_ids[(idx * 3) % len(sample_paper_ids)]

        if idx in (75, 76, 79, 80):
            # Anonymous guest traffic (user_id IS NULL) for RIGHT / FULL OUTER JOIN demo
            uid = None
        else:
            uid = active_user_ids[(idx - 1) % len(active_user_ids)]

        action = actions[(idx - 1) % len(actions)]
        fmt = "JSON" if (idx % 19 == 0) else formats[action]
        status = statuses[(idx - 1) % len(statuses)]
        ip = ips[(idx - 1) % len(ips)]
        logged_dt = base_dt + datetime.timedelta(days=(idx * 4) % 330, hours=(idx * 3) % 24, minutes=(idx * 7) % 60)

        download_logs_rows.append({
            "log_id": idx,
            "paper_id": pid,
            "user_id": uid,
            "action_type": action,
            "export_format": fmt,
            "status": status,
            "client_ip": ip,
            "logged_at": logged_dt.strftime("%Y-%m-%d %H:%M:%S"),
        })

    return {
        "database": DB_NAME,
        "dialect": "mssql",
        "tables": {
            "campuses": campuses_rows,
            "departments": departments_rows,
            "courses": courses_rows,
            "instructors": instructors_rows,
            "academic_batches": academic_batches_rows,
            "exam_types": exam_types_rows,
            "papers": papers_rows,
            "paper_files": paper_files_rows,
            "users": users_rows,
            "download_logs": download_logs_rows,
        },
    }


def get_dataset_cached(
    cache_file: Path,
    get_cached_papers_fn,
    pdf_cache_dir: Path,
    honorifics: list[str],
    safe_name_fn,
    build_filename_fn,
) -> dict:
    """Return normalized 10-table dataset cached by cache_file mtime/size."""
    try:
        st = cache_file.stat()
        cache_key = (st.st_mtime_ns, st.st_size)
    except OSError:
        cache_key = None

    if _DATASET_CACHE["data"] is not None and _DATASET_CACHE["key"] == cache_key and cache_key is not None:
        return _DATASET_CACHE["data"]

    papers_raw = get_cached_papers_fn()
    dataset = build_normalized_dataset(
        papers_raw=papers_raw,
        pdf_cache_dir=pdf_cache_dir,
        honorifics=honorifics,
        safe_name_fn=safe_name_fn,
        build_filename_fn=build_filename_fn,
    )
    _DATASET_CACHE["key"] = cache_key
    _DATASET_CACHE["data"] = dataset
    return dataset


def with_base_url(dataset: dict, base_url: str) -> dict:
    """Return a thread-safe copy of dataset with absolute paper view/download URLs."""
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return dataset
    tables = dict(dataset["tables"])
    tables["paper_files"] = [
        {
            **r,
            "view_url": f"{base}{r['view_url']}" if r["view_url"].startswith("/") else r["view_url"],
            "download_url": f"{base}{r['download_url']}" if r["download_url"].startswith("/") else r["download_url"],
        }
        for r in dataset["tables"]["paper_files"]
    ]
    return {
        "database": dataset["database"],
        "dialect": dataset["dialect"],
        "tables": tables,
    }


def build_schema_payload(dataset: dict) -> dict:
    tables_info = {}
    for tname in TABLE_ORDER:
        rows = dataset["tables"][tname]
        meta = TABLE_META[tname]
        tables_info[tname] = {
            "primary_key": meta["pk"],
            "identity": meta["identity"],
            "provenance": meta["provenance"],
            "column_count": len(meta["columns"]),
            "columns": meta["columns"],
            "row_count": len(rows),
        }
    return {
        "database": dataset["database"],
        "dialect": dataset["dialect"],
        "table_count": len(TABLE_ORDER),
        "table_order": TABLE_ORDER,
        "tables": tables_info,
    }


def table_to_csv_text(table_name: str, rows: list[dict]) -> str:
    cols = TABLE_META[table_name]["columns"]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(cols)
    for row in rows:
        writer.writerow(["" if row.get(c) is None else row.get(c) for c in cols])
    return buf.getvalue()


def _sql_literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("\r", " ").replace("\n", " ").replace("\x00", "")
    escaped = text.replace("'", "''")
    return f"N'{escaped}'"


def _chunked(items: list, size: int = 200):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def generate_tsql_ddl_and_seed(dataset: dict) -> str:
    """Generate idempotent MS SQL Server DDL + chunked INSERT seed script."""
    lines = [
        f"-- MS SQL Server Schema & Seed Dump for {DB_NAME}",
        "-- Generated dynamically from COMSATS Past Papers Vault",
        "",
        f"IF DB_ID(N'{DB_NAME}') IS NULL",
        "BEGIN",
        f"    CREATE DATABASE [{DB_NAME}];",
        "END",
        "GO",
        f"USE [{DB_NAME}];",
        "GO",
        "",
        "-- 1. Create 10 Normalized Tables",
        """IF OBJECT_ID(N'dbo.campuses', N'U') IS NULL
CREATE TABLE dbo.campuses (
    campus_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_campuses PRIMARY KEY,
    campus_code NVARCHAR(10) NOT NULL CONSTRAINT UQ_campuses_code UNIQUE,
    campus_name NVARCHAR(100) NOT NULL CONSTRAINT UQ_campuses_name UNIQUE,
    city NVARCHAR(60) NOT NULL,
    province NVARCHAR(60) NOT NULL,
    region NVARCHAR(40) NOT NULL,
    website_url NVARCHAR(200) NULL,
    is_active BIT NOT NULL CONSTRAINT DF_campuses_active DEFAULT 1
);
GO""",
        """IF OBJECT_ID(N'dbo.departments', N'U') IS NULL
CREATE TABLE dbo.departments (
    dept_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_departments PRIMARY KEY,
    dept_code NVARCHAR(10) NOT NULL CONSTRAINT UQ_departments_code UNIQUE,
    dept_name NVARCHAR(120) NOT NULL,
    faculty_name NVARCHAR(120) NOT NULL,
    primary_campus_id INT NULL CONSTRAINT FK_departments_campus FOREIGN KEY REFERENCES dbo.campuses(campus_id),
    head_name NVARCHAR(100) NULL,
    office_room NVARCHAR(40) NULL,
    created_at DATETIME2(0) NOT NULL CONSTRAINT DF_departments_created DEFAULT SYSUTCDATETIME()
);
GO""",
        """IF OBJECT_ID(N'dbo.courses', N'U') IS NULL
CREATE TABLE dbo.courses (
    course_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_courses PRIMARY KEY,
    course_code NVARCHAR(20) NOT NULL CONSTRAINT UQ_courses_code UNIQUE,
    course_title NVARCHAR(180) NOT NULL,
    acronym NVARCHAR(15) NOT NULL,
    dept_id INT NOT NULL CONSTRAINT FK_courses_dept FOREIGN KEY REFERENCES dbo.departments(dept_id),
    credit_hours TINYINT NOT NULL CONSTRAINT DF_courses_credits DEFAULT 3 CONSTRAINT CK_courses_credits CHECK (credit_hours BETWEEN 1 AND 6),
    course_level NVARCHAR(20) NOT NULL CONSTRAINT CK_courses_level CHECK (course_level IN (N'Introductory', N'Intermediate', N'Advanced', N'Graduate')),
    prerequisite_course_id INT NULL CONSTRAINT FK_courses_prereq FOREIGN KEY REFERENCES dbo.courses(course_id)
);
GO""",
        """IF OBJECT_ID(N'dbo.instructors', N'U') IS NULL
CREATE TABLE dbo.instructors (
    instructor_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_instructors PRIMARY KEY,
    honorific NVARCHAR(20) NULL,
    full_name NVARCHAR(120) NOT NULL CONSTRAINT UQ_instructors_full_name UNIQUE,
    clean_name NVARCHAR(100) NOT NULL,
    primary_campus_id INT NULL CONSTRAINT FK_instructors_campus FOREIGN KEY REFERENCES dbo.campuses(campus_id),
    dept_id INT NULL CONSTRAINT FK_instructors_dept FOREIGN KEY REFERENCES dbo.departments(dept_id),
    designation NVARCHAR(50) NOT NULL,
    email NVARCHAR(150) NULL,
    supervisor_id INT NULL CONSTRAINT FK_instructors_supervisor FOREIGN KEY REFERENCES dbo.instructors(instructor_id)
);
GO""",
        """IF OBJECT_ID(N'dbo.academic_batches', N'U') IS NULL
CREATE TABLE dbo.academic_batches (
    batch_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_academic_batches PRIMARY KEY,
    batch_code NVARCHAR(15) NOT NULL CONSTRAINT UQ_batches_code UNIQUE,
    term_name NVARCHAR(15) NOT NULL CONSTRAINT CK_batches_term CHECK (term_name IN (N'Spring', N'Fall', N'Summer', N'Unknown')),
    academic_year SMALLINT NULL CONSTRAINT CK_batches_year CHECK (academic_year IS NULL OR academic_year BETWEEN 2000 AND 2035),
    term_order TINYINT NOT NULL,
    start_date DATE NULL,
    end_date DATE NULL,
    is_current BIT NOT NULL CONSTRAINT DF_batches_current DEFAULT 0
);
GO""",
        """IF OBJECT_ID(N'dbo.exam_types', N'U') IS NULL
CREATE TABLE dbo.exam_types (
    exam_type_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_exam_types PRIMARY KEY,
    exam_type NVARCHAR(30) NOT NULL,
    exam_category NVARCHAR(20) NOT NULL CONSTRAINT CK_exam_category CHECK (exam_category IN (N'Theory', N'Lab')),
    display_label NVARCHAR(60) NOT NULL,
    weightage_pct DECIMAL(5,2) NOT NULL CONSTRAINT CK_exam_weightage CHECK (weightage_pct BETWEEN 0 AND 100),
    duration_mins SMALLINT NOT NULL CONSTRAINT CK_exam_duration CHECK (duration_mins > 0),
    total_marks SMALLINT NOT NULL CONSTRAINT CK_exam_marks CHECK (total_marks > 0),
    description NVARCHAR(255) NULL,
    CONSTRAINT UQ_exam_types_pair UNIQUE (exam_type, exam_category)
);
GO""",
        """IF OBJECT_ID(N'dbo.papers', N'U') IS NULL
CREATE TABLE dbo.papers (
    paper_id INT NOT NULL CONSTRAINT PK_papers PRIMARY KEY,
    course_id INT NOT NULL CONSTRAINT FK_papers_course FOREIGN KEY REFERENCES dbo.courses(course_id),
    instructor_id INT NOT NULL CONSTRAINT FK_papers_instructor FOREIGN KEY REFERENCES dbo.instructors(instructor_id),
    campus_id INT NULL CONSTRAINT FK_papers_campus FOREIGN KEY REFERENCES dbo.campuses(campus_id),
    batch_id INT NULL CONSTRAINT FK_papers_batch FOREIGN KEY REFERENCES dbo.academic_batches(batch_id),
    exam_type_id INT NOT NULL CONSTRAINT FK_papers_exam_type FOREIGN KEY REFERENCES dbo.exam_types(exam_type_id),
    variant NVARCHAR(5) NOT NULL CONSTRAINT DF_papers_variant DEFAULT N'01',
    paper_title NVARCHAR(240) NOT NULL,
    uploaded_at DATETIME2(0) NOT NULL,
    availability_status NVARCHAR(20) NOT NULL CONSTRAINT DF_papers_status DEFAULT N'Available' CONSTRAINT CK_papers_status CHECK (availability_status IN (N'Available', N'Archived', N'Pending Review')),
    source_system NVARCHAR(40) NOT NULL CONSTRAINT DF_papers_source DEFAULT N'CUI Archive Cache'
);
GO""",
        """IF OBJECT_ID(N'dbo.paper_files', N'U') IS NULL
CREATE TABLE dbo.paper_files (
    file_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_paper_files PRIMARY KEY,
    paper_id INT NOT NULL CONSTRAINT UQ_paper_files_paper UNIQUE CONSTRAINT FK_paper_files_paper FOREIGN KEY REFERENCES dbo.papers(paper_id),
    file_name NVARCHAR(260) NOT NULL,
    storage_path NVARCHAR(400) NOT NULL,
    view_url NVARCHAR(300) NULL,
    download_url NVARCHAR(300) NULL,
    gdrive_file_id NVARCHAR(128) NULL,
    gdrive_view_url NVARCHAR(300) NULL,
    gdrive_download_url NVARCHAR(300) NULL,
    mime_type NVARCHAR(60) NOT NULL CONSTRAINT DF_paper_files_mime DEFAULT N'application/pdf',
    file_size_bytes BIGINT NULL CONSTRAINT CK_paper_files_size CHECK (file_size_bytes IS NULL OR file_size_bytes >= 0),
    checksum_sha256 CHAR(64) NULL,
    watermark_stripped BIT NOT NULL CONSTRAINT DF_paper_files_wm DEFAULT 1,
    cached_at DATETIME2(0) NULL
);
GO""",
        """IF OBJECT_ID(N'dbo.users', N'U') IS NULL
CREATE TABLE dbo.users (
    user_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_users PRIMARY KEY,
    username NVARCHAR(50) NOT NULL CONSTRAINT UQ_users_username UNIQUE,
    full_name NVARCHAR(100) NOT NULL,
    email NVARCHAR(150) NOT NULL CONSTRAINT UQ_users_email UNIQUE,
    role_name NVARCHAR(20) NOT NULL CONSTRAINT CK_users_role CHECK (role_name IN (N'admin', N'editor', N'student', N'viewer')),
    campus_id INT NULL CONSTRAINT FK_users_campus FOREIGN KEY REFERENCES dbo.campuses(campus_id),
    is_active BIT NOT NULL CONSTRAINT DF_users_active DEFAULT 1,
    created_at DATETIME2(0) NOT NULL CONSTRAINT DF_users_created DEFAULT SYSUTCDATETIME()
);
GO""",
        """IF OBJECT_ID(N'dbo.download_logs', N'U') IS NULL
CREATE TABLE dbo.download_logs (
    log_id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_download_logs PRIMARY KEY,
    paper_id INT NULL CONSTRAINT FK_download_logs_paper FOREIGN KEY REFERENCES dbo.papers(paper_id),
    user_id INT NULL CONSTRAINT FK_download_logs_user FOREIGN KEY REFERENCES dbo.users(user_id),
    action_type NVARCHAR(20) NOT NULL CONSTRAINT CK_download_logs_action CHECK (action_type IN (N'VIEW', N'DOWNLOAD', N'ZIP_EXPORT')),
    export_format NVARCHAR(10) NOT NULL CONSTRAINT CK_download_logs_format CHECK (export_format IN (N'PDF', N'ZIP', N'JSON')),
    status NVARCHAR(20) NOT NULL CONSTRAINT CK_download_logs_status CHECK (status IN (N'SUCCESS', N'FAILED', N'RATE_LIMITED')),
    client_ip NVARCHAR(45) NOT NULL,
    logged_at DATETIME2(0) NOT NULL
);
GO""",
        "",
        "-- 2. Seed Data (chunked <= 200 rows per INSERT batch for MS SQL Server)",
    ]

    self_fk_updates = []
    for tname in TABLE_ORDER:
        meta = TABLE_META[tname]
        cols = meta["columns"]
        rows = dataset["tables"][tname]
        if not rows:
            continue

        cols_sql = ", ".join(f"[{c}]" for c in cols)
        lines.append(f"IF NOT EXISTS (SELECT 1 FROM dbo.[{tname}])")
        lines.append("BEGIN")
        if meta["identity"]:
            lines.append(f"    SET IDENTITY_INSERT dbo.[{tname}] ON;")

        for batch in _chunked(rows, 200):
            lines.append(f"    INSERT INTO dbo.[{tname}] ({cols_sql}) VALUES")
            value_lines = []
            for r in batch:
                row_copy = dict(r)
                if tname == "courses" and row_copy.get("prerequisite_course_id") is not None:
                    self_fk_updates.append(
                        f"UPDATE dbo.courses SET prerequisite_course_id = {row_copy['prerequisite_course_id']} WHERE course_id = {row_copy['course_id']};"
                    )
                    row_copy["prerequisite_course_id"] = None
                elif tname == "instructors" and row_copy.get("supervisor_id") is not None:
                    self_fk_updates.append(
                        f"UPDATE dbo.instructors SET supervisor_id = {row_copy['supervisor_id']} WHERE instructor_id = {row_copy['instructor_id']};"
                    )
                    row_copy["supervisor_id"] = None
                vals = ", ".join(_sql_literal(row_copy.get(c)) for c in cols)
                value_lines.append(f"        ({vals})")
            lines.append(",\n".join(value_lines) + ";")

        if meta["identity"]:
            lines.append(f"    SET IDENTITY_INSERT dbo.[{tname}] OFF;")
        lines.append("END")
        lines.append("GO")
        lines.append("")

    if self_fk_updates:
        lines.append("-- 3. Wire Self-Referencing Foreign Keys (courses prerequisites & instructor supervisors)")
        lines.extend(self_fk_updates)
        lines.append("GO")

    return "\n".join(lines) + "\n"
