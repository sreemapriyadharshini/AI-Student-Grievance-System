import json
import re
import PIL.Image
from google import genai
from config import GEMINI_API_KEY
from dotenv import load_dotenv

load_dotenv()

client = genai.Client(api_key=GEMINI_API_KEY)

PROMPT_TEMPLATE = """
You are a Senior Academic Coordinator at Sri Ramakrishna Engineering College (SREC).

Analyze this student grievance and determine the correct department to route it to.

Student Department: {dept}
Complaint: {input_desc}

ROUTING RULES (strictly follow this priority order):

1. ESCALATION / FOLLOW-UP — check this FIRST before location:
   - NO RESPONSE TO PREVIOUS GRIEVANCE / GRIEVANCE IGNORED / NOT RESOLVED → "Grievance Redressal Committee"
   - WANT TO ESCALATE / NO ACTION TAKEN / COMPLAINT IGNORED → "Grievance Redressal Committee"
   - PREVIOUSLY SUBMITTED BUT NO REPLY → "Grievance Redressal Committee"

2. LOCATION FIRST — location overrides problem type:
   - Problem IN LIBRARY / library wifi / library computer / library seating → "Librarian"
   - Problem IN HOSTEL / hostel room / mess / dormitory / hostel bathroom → "Hostel Warden"
   - Problem IN CLASSROOM / lecture hall / department building / class bench / class fan → "{dept} HOD"
   - Problem IN COMPUTER LAB / system lab / programming lab → "Computer Maintenance Cell"
   - Problem IN EXAM HALL / exam centre / COE office → "Controller of Examinations"
   - Problem IN BOOK DEPOT / book store / stationery shop → "Book Depot"
   - Problem IN CANTEEN / campus canteen / food court → "Admin Office"
   - Problem IN SPORTS GROUND / playground / gym / sports room → "Student Affairs Cell"
   - Problem IN RESEARCH LAB / research centre → "Research Committee"
   - Problem AT CAMPUS GATE / security / parking → "Admin Office"
   - Problem IN ADMIN BLOCK / admin office → "Admin Office"

3. PROBLEM TYPE — only if no specific location mentioned:
   - FACULTY / TEACHING / ATTENDANCE / SYLLABUS / MENTOR / ACADEMIC → "{dept} HOD"
   - BROKEN FURNITURE (bench/chair/desk/table) in dept or classroom → "{dept} HOD"
   - PROJECTOR / COMPUTER / SYSTEM not working IN CLASSROOM → "{dept} HOD"
   - PROJECTOR / COMPUTER / SYSTEM not working IN LAB → "Computer Maintenance Cell"
   - EXAM / RESULT / HALL TICKET / MARKS / REVALUATION / GRADE → "Controller of Examinations"
   - FEES / PAYMENT / SCHOLARSHIP / FINE / ACCOUNTS / CHALLAN → "Admin Office"
   - RAGGING / BULLYING / THREAT / VIOLENCE / INTIMIDATION → "Anti Ragging Committee"
   - DRUGS / ALCOHOL / SMOKING / SUBSTANCE ABUSE → "Anti Drug Committee"
   - WOMEN / GENDER / SEXUAL HARASSMENT / ABUSE → "Internal Complaints Committee"
   - DISCIPLINE / CONDUCT / MISBEHAVIOUR / WELFARE → "Discipline & Welfare Committee"
   - RESEARCH / PROJECT FUNDING / PAPER / PATENT → "Research Committee"
   - EVENTS / SPORTS / CULTURAL / FEST / NSS → "Student Affairs Cell"
   - CAMPUS WIFI / WATER / ELECTRICITY / GENERAL CAMPUS MAINTENANCE → "Admin Office"

4. DEFAULT → "{dept} HOD"

CRITICAL RULES (never break these):
   - Grievance ignored / no response / want to escalate → ALWAYS "Grievance Redressal Committee"
   - ANY problem inside CLASSROOM or DEPARTMENT BUILDING → ALWAYS "{dept} HOD"
   - Computer/projector NOT WORKING IN CLASSROOM → "{dept} HOD", never CMC
   - Computer/system broken IN COMPUTER LAB → "Computer Maintenance Cell"
   - Fan/AC/light IN CLASSROOM → "{dept} HOD"
   - Fan/AC/light IN HOSTEL → "Hostel Warden"
   - Do NOT route classroom issues to Admin Office or CMC
   - Do NOT route hostel issues to Admin Office
   - When location is unclear → default to "{dept} HOD"
   - Replace {{dept}} with actual department: {dept}

EXAMPLES (learn from these):
   - "my previously submitted grievances have not received a response" (CSE) → "Grievance Redressal Committee"
   - "grievance not resolved yet, want to escalate" (ECE) → "Grievance Redressal Committee"
   - "no action taken on my complaint" (IT) → "Grievance Redressal Committee"
   - "i want to escalate my issue" (MECH) → "Grievance Redressal Committee"
   - "projector not working in my class" (CSE) → "CSE HOD"
   - "computer lab systems are down" (ECE) → "Computer Maintenance Cell"
   - "broken bench in classroom" (MECH) → "MECH HOD"
   - "wifi not working in library" (IT) → "Librarian"
   - "hostel room fan broken" (CSE) → "Hostel Warden"
   - "faculty not teaching properly" (EEE) → "EEE HOD"
   - "ragging happening in campus" (CSE) → "Anti Ragging Committee"
   - "fees not updated in portal" (AERO) → "Admin Office"
   - "food quality bad in canteen" (CSE) → "Admin Office"
   - "sports equipment missing in gym" (ECE) → "Student Affairs Cell"
   - "exam hall AC not working" (IT) → "Controller of Examinations"
   - "book depot overcharging for books" (MECH) → "Book Depot"
   - "my class fan is not working" (CSE) → "CSE HOD"
   - "research lab equipment broken" (ECE) → "Research Committee"
   - "my classroom projector is not working" (CSE) → "CSE HOD"
   - "campus gate security misbehaving" (IT) → "Admin Office"
   - "hostel mess food quality poor" (AERO) → "Hostel Warden"
   - "attendance not updated by faculty" (BME) → "BME HOD"
   - "student smoking near campus" (CSE) → "Anti Drug Committee"
   - "cultural fest budget not approved" (ECE) → "Student Affairs Cell"

Return ONLY valid JSON (no markdown, no explanation, no extra text):

{{
  "category": "Academic | Finance | Infrastructure | Discipline | Hostel | Library | Other",
  "priority": "High | Medium | Low",
  "route_to": "Exact name — e.g: CSE HOD / Librarian / Hostel Warden / Grievance Redressal Committee",
  "summary": "One line summary of the complaint",
  "is_emergency": true or false,
  "is_abusive": true or false,
  "description": "2-3 sentence professional description"
}}
"""

FALLBACK = {
    "category": "Other",
    "priority": "Medium",
    "route_to": "Admin Office",
    "summary": "Grievance submitted — under review",
    "is_emergency": False,
    "is_abusive": False,
    "description": "System fallback routing. Please review manually."
}


def analyze_text(text, dept):
    try:
        prompt = PROMPT_TEMPLATE.format(
            dept=dept,
            input_desc=f'"{text}"'
        )
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )
        result = parse_response(response.text)

        if "{dept}" in result.get("route_to", ""):
            result["route_to"] = result["route_to"].replace("{dept}", dept)

        return result

    except Exception as e:
        print("Gemini Text Error:", e)
        return FALLBACK


def analyze_image(image_path, dept, extra_text=""):
    try:
        image = PIL.Image.open(image_path)
        prompt = PROMPT_TEMPLATE.format(
            dept=dept,
            input_desc=f'Image uploaded by a {dept} department student. {extra_text} Analyze the image carefully, describe what problem you see, identify the location, then route accordingly.'
        )
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[prompt, image]
        )
        result = parse_response(response.text)

        if "{dept}" in result.get("route_to", ""):
            result["route_to"] = result["route_to"].replace("{dept}", dept)

        return result

    except Exception as e:
        print("Gemini Image Error:", e)
        return FALLBACK


def parse_response(raw):
    try:
        clean = re.sub(r'```json|```|json', '', raw).strip()
        result = json.loads(clean)

        required = ["category", "priority", "route_to",
                    "summary", "is_emergency", "is_abusive", "description"]
        for field in required:
            if field not in result:
                result[field] = FALLBACK[field]

        result["route_to"] = result["route_to"].strip()
        return result

    except Exception as e:
        print("Parse Error:", e)
        return FALLBACK


# ── TEST ──
if __name__ == "__main__":
    import time
    test_cases = [
        ("wifi not working in library", "CSE"),
        ("hostel bathroom has no water", "ECE"),
        ("faculty not teaching properly", "MECH"),
        ("exam results delayed", "IT"),
        ("student using drugs in campus", "CSE"),
        ("fees payment issue", "AERO"),
        ("projector broken in classroom", "CSE"),
        ("my previously submitted grievances have not received a response", "CSE"),
        ("grievance not resolved, want to escalate", "ECE"),
        ("broken bench in my classroom", "CSE"),
        ("computer lab systems not working", "ECE"),
        ("food quality bad in canteen", "IT"),
        ("hostel mess food is bad", "AERO"),
        ("research lab equipment broken", "ECE"),
        ("attendance not updated by faculty", "BME"),
    ]

    for text, dept in test_cases:
        result = analyze_text(text, dept)
        print(f"Input : {text}")
        print(f"Routes: {result['route_to']}")
        print(f"Categ : {result['category']}")
        print("─" * 50)
        time.sleep(4)
