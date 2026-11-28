"""Sample pack: three fictional roles from different fields, each with five fictional CVs, a gold
rubric and hand-labelled expected outcomes.

TalentScope is job-agnostic — the samples deliberately span customer success, clinical nursing and
finance so the demo (and the eval suite) show the same harness working on very different JDs.
Used for (1) one-click "Load sample role" and (2) the evaluation suite. All people, employers and
hospitals are invented. Facts are hand-labelled so loading a sample is instant and evals measure
scoring quality only.
"""
from __future__ import annotations

# ════════════════════════════════════════════════════════════════════════════════
# 1. Customer Success Manager (B2B SaaS)
# ════════════════════════════════════════════════════════════════════════════════
CSM = {
    "key": "customer-success",
    "domain": "Customer success · B2B SaaS",
    "job": {
        "title": "Customer Success Manager",
        "department": "Customer Success",
        "location": "Remote (EMEA)",
        "description": """Lumen Analytics sells a reporting platform to mid-market finance teams. Our Customer Success
Managers own a book of ~40 accounts after the sale and are measured on retention and expansion.

What you'll do
- Own onboarding and adoption for a portfolio of mid-market accounts (ARR $20k-$150k).
- Run quarterly business reviews with finance leaders and turn product usage into business outcomes.
- Forecast renewals, spot churn risk early and run save plays with Product and Support.
- Identify expansion opportunities and hand qualified upsells to Account Executives.

Must have
- 3+ years in customer success or account management for a B2B SaaS product.
- A track record on retention metrics (gross/net revenue retention, churn, renewals).
- Comfortable running executive-level QBRs and difficult conversations.
- Fluent written and spoken English.

Nice to have
- Experience with Gainsight or ChurnZero and Salesforce.
- Background selling to or working in finance teams.

Notice period of 6 weeks or less.""",
        "knockouts": {"min_years": 3, "max_notice_weeks": 6, "languages": ["english"]},
    },
    "rubric": [
        {"id": "retention_track_record", "name": "Retention track record", "kind": "must", "weight": 5,
         "description": "Measurable results on churn, renewals, GRR or NRR for a B2B portfolio.",
         "signals": ["NRR/GRR or churn figures", "renewal rate", "owned a book of accounts"]},
        {"id": "saas_cs_experience", "name": "B2B SaaS customer success", "kind": "must", "weight": 4,
         "description": "Post-sale ownership of SaaS accounts: onboarding, adoption, health scoring.",
         "signals": ["onboarding programmes", "health scores", "adoption metrics"]},
        {"id": "executive_communication", "name": "Executive communication", "kind": "must", "weight": 4,
         "description": "Runs QBRs with senior stakeholders and handles escalations.",
         "signals": ["QBRs with VPs/CFOs", "escalation handling", "executive sponsors"]},
        {"id": "expansion", "name": "Expansion & commercial sense", "kind": "must", "weight": 3,
         "description": "Spots and progresses upsell/cross-sell opportunities.",
         "signals": ["upsell revenue", "expansion pipeline", "partnering with AEs"]},
        {"id": "cs_tooling", "name": "CS tooling", "kind": "nice", "weight": 2,
         "description": "Gainsight/ChurnZero/Salesforce used to run the book.",
         "signals": ["Gainsight", "ChurnZero", "Salesforce dashboards"]},
        {"id": "finance_domain", "name": "Finance-team domain knowledge", "kind": "nice", "weight": 2,
         "description": "Understands how finance teams work (close, reporting, FP&A).",
         "signals": ["sold to CFOs", "finance background", "FP&A tools"]},
        {"id": "unsupported_claims", "name": "Unsupported claims", "kind": "red_flag", "weight": 2,
         "description": "Senior titles or buzzwords with no measurable outcomes behind them.",
         "signals": ["VP title at a tiny company with short tenure", "no metrics anywhere"]},
    ],
    "cvs": [
        {
            "key": "sara", "file_name": "Sara_Mendes_CV.pdf", "strongest": True,
            "expected": {"min": 75, "max": 100, "bands": ["strong_yes", "yes"], "knockout": True},
            "facts": {"full_name": "Sara Mendes", "email": "sara.mendes@example.com", "location": "Lisbon, Portugal",
                      "years_experience": 6, "current_title": "Senior Customer Success Manager",
                      "work_authorization": ["Portugal"], "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["customer success", "gainsight", "salesforce", "qbrs", "renewals", "onboarding"],
                      "education": ["BA Business Administration, Nova SBE (2018)"], "languages": ["English", "Portuguese", "Spanish"],
                      "timeline": [{"title": "Senior Customer Success Manager", "company": "Ledgerly", "start": "2021-02", "end": "present", "employment_type": "full_time"},
                                   {"title": "Customer Success Manager", "company": "Taskwise", "start": "2018-09", "end": "2021-01", "employment_type": "full_time"}]},
            "text": """Sara Mendes
Lisbon, Portugal · sara.mendes@example.com · +351 900 000 000

PROFILE
Customer success manager with 6 years in B2B SaaS, focused on retention and expansion for mid-market finance teams.

EXPERIENCE
Senior Customer Success Manager — Ledgerly (accounting SaaS), Feb 2021 – Present
- Own a book of 45 mid-market accounts worth $3.2M ARR; net revenue retention of 118% and gross retention of 94% in 2024.
- Run quarterly business reviews with CFOs and finance directors, tying product usage to close-time savings.
- Built a churn early-warning health score in Gainsight that cut logo churn from 11% to 6% in one year.
- Sourced $410k of expansion pipeline and closed it jointly with Account Executives.

Customer Success Manager — Taskwise (project management SaaS), Sep 2018 – Jan 2021
- Onboarded 120+ SMB customers; reduced time-to-first-value from 30 to 12 days with a new onboarding playbook.
- Handled executive escalations and led save plays that retained $180k ARR.

SKILLS
Gainsight, Salesforce, QBRs, renewals forecasting, onboarding programmes, executive stakeholder management

EDUCATION
BA Business Administration, Nova SBE (2018)

Languages: English (fluent), Portuguese (native), Spanish. Notice period: 4 weeks.""",
        },
        {
            "key": "kwame", "file_name": "Kwame_Asante_CV.docx",
            "expected": {"min": 40, "max": 75, "bands": ["yes", "maybe"], "knockout": True},
            "facts": {"full_name": "Kwame Asante", "email": "kwame.asante@example.com", "location": "Accra, Ghana (remote)",
                      "years_experience": 4, "current_title": "Account Manager", "work_authorization": ["Ghana"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["account management", "hubspot", "client retention", "presentations"],
                      "education": ["BSc Marketing, University of Ghana (2020)"], "languages": ["English", "Twi"],
                      "timeline": [{"title": "Account Manager", "company": "Brightway Digital (agency)", "start": "2021-03", "end": "present", "employment_type": "full_time"},
                                   {"title": "Client Services Associate", "company": "Brightway Digital (agency)", "start": "2020-07", "end": "2021-02", "employment_type": "full_time"}]},
            "text": """Kwame Asante
Accra, Ghana (remote) · kwame.asante@example.com

PROFILE
Account manager with 4 years looking after marketing-agency clients; keen to move into SaaS customer success.

EXPERIENCE
Account Manager — Brightway Digital (marketing agency), Mar 2021 – Present
- Manage 18 retainer clients; renewed 15 of 18 contracts in 2024.
- Present monthly performance reports to marketing directors and handle escalations.
- Grew two accounts by adding social media retainers worth $60k per year.

Client Services Associate — Brightway Digital, Jul 2020 – Feb 2021
- Coordinated campaign delivery and client communication in HubSpot.

SKILLS
Account management, client retention, HubSpot, presentations, stakeholder communication

EDUCATION
BSc Marketing, University of Ghana (2020)

Languages: English (fluent), Twi. Available with 4 weeks' notice.""",
        },
        {
            "key": "priya", "file_name": "Priya_Nair_CV.pdf",
            "expected": {"min": 0, "max": 50, "bands": ["no", "maybe"], "knockout": True},
            "facts": {"full_name": "Priya Nair", "email": "priya.nair@example.com", "location": "Dubai, UAE",
                      "years_experience": 3.5, "current_title": "VP of Customer Experience",
                      "work_authorization": ["United Arab Emirates"], "needs_sponsorship": False, "notice_period_weeks": 2,
                      "skills": ["customer success", "gainsight", "churnzero", "salesforce", "zendesk", "nps", "okrs",
                                 "growth hacking", "ai", "blockchain", "customer journey mapping"],
                      "education": ["BCom, University of Mumbai (2020)"], "languages": ["English", "Hindi", "Malayalam"],
                      "timeline": [{"title": "VP of Customer Experience", "company": "Zapply (3-person startup)", "start": "2024-04", "end": "present", "employment_type": "full_time"},
                                   {"title": "Retail Sales Associate", "company": "City Electronics", "start": "2021-06", "end": "2024-03", "employment_type": "full_time"}]},
            "text": """Priya Nair
Dubai, UAE · priya.nair@example.com

SUMMARY
Visionary, customer-obsessed VP of Customer Experience and world-class retention expert who leverages synergies
to delight customers at scale.

EXPERIENCE
VP of Customer Experience — Zapply (3-person startup), Apr 2024 – Present
- Spearheaded the customer experience vision.
- Drove best-in-class customer journeys leveraging AI.

Retail Sales Associate — City Electronics, Jun 2021 – Mar 2024
- Helped walk-in customers choose laptops and phones.
- Exceeded monthly store targets.

SKILLS
Customer Success, Gainsight, ChurnZero, Salesforce, Zendesk, NPS, OKRs, Growth Hacking, AI, Blockchain,
Customer Journey Mapping

EDUCATION
BCom, University of Mumbai (2020)

Languages: English, Hindi, Malayalam. Notice period: 2 weeks.""",
        },
        {
            "key": "tom", "file_name": "Tom_Becker_CV.pdf",
            "expected": {"min": 45, "max": 95, "bands": ["strong_yes", "yes", "maybe"], "knockout": False},
            "facts": {"full_name": "Tom Becker", "email": "tom.becker@example.com", "location": "Berlin, Germany",
                      "years_experience": 5, "current_title": "Customer Success Manager", "work_authorization": ["Germany"],
                      "needs_sponsorship": False, "notice_period_weeks": 12,
                      "skills": ["customer success", "churnzero", "salesforce", "renewals", "qbrs"],
                      "education": ["MSc Management, TU Berlin (2019)"], "languages": ["German", "English"],
                      "timeline": [{"title": "Customer Success Manager", "company": "Shiftbase", "start": "2019-10", "end": "present", "employment_type": "full_time"}]},
            "text": """Tom Becker
Berlin, Germany · tom.becker@example.com

PROFILE
Customer success manager, 5 years in HR-tech SaaS.

EXPERIENCE
Customer Success Manager — Shiftbase (workforce SaaS), Oct 2019 – Present
- Manage 35 mid-market accounts ($1.9M ARR) with 96% gross retention.
- Run QBRs with HR directors; introduced ChurnZero playbooks for renewal risk.
- Generated $150k of expansion through seat upgrades.

SKILLS
ChurnZero, Salesforce, renewals, QBRs, onboarding

EDUCATION
MSc Management, TU Berlin (2019)

Languages: German (native), English (fluent). Notice period: 3 months (12 weeks).""",
        },
        {
            "key": "lina", "file_name": "Lina_Haddad_CV.docx",
            "expected": {"min": 25, "max": 65, "bands": ["maybe", "no", "yes"], "knockout": True},
            "facts": {"full_name": "Lina Haddad", "email": "lina.haddad@example.com", "location": "Amman, Jordan",
                      "years_experience": 3, "current_title": "Customer Support Team Lead", "work_authorization": ["Jordan"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["zendesk", "intercom", "customer support", "onboarding", "salesforce"],
                      "education": ["BA English Literature, University of Jordan (2021)"], "languages": ["Arabic", "English", "French"],
                      "timeline": [{"title": "Customer Support Team Lead", "company": "Payflow", "start": "2023-05", "end": "present", "employment_type": "full_time"},
                                   {"title": "Customer Support Specialist", "company": "Payflow", "start": "2021-09", "end": "2023-04", "employment_type": "full_time"}]},
            "text": """Lina Haddad
Amman, Jordan · lina.haddad@example.com

SUMMARY
Support team lead at a payments SaaS, 3 years in, moving towards customer success.

EXPERIENCE
Customer Support Team Lead — Payflow (payments SaaS), May 2023 – Present
- Lead a team of 5 agents; CSAT of 4.8/5 across 2,000 tickets per month.
- Started a weekly onboarding webinar for new merchants that reduced onboarding tickets by 30%.
- Partner with account managers on at-risk merchants and joined 6 renewal calls in 2024.

Customer Support Specialist — Payflow, Sep 2021 – Apr 2023
- Resolved technical and billing tickets in Zendesk and Intercom.

SKILLS
Zendesk, Intercom, Salesforce, onboarding, customer support, team leadership

EDUCATION
BA English Literature, University of Jordan (2021)

Languages: Arabic (native), English (fluent), French. Notice period: 4 weeks.""",
        },
    ],
}

# ════════════════════════════════════════════════════════════════════════════════
# 2. ICU Registered Nurse (healthcare)
# ════════════════════════════════════════════════════════════════════════════════
NURSE = {
    "key": "icu-nurse",
    "domain": "Healthcare · critical care",
    "job": {
        "title": "Registered Nurse — Intensive Care Unit",
        "department": "Critical Care",
        "location": "St. Agnes General Hospital (on-site, rotating shifts)",
        "description": """St. Agnes General Hospital (a fictional 600-bed teaching hospital) is hiring registered nurses for its
24-bed adult ICU.

Responsibilities
- Provide direct care to critically ill adults, including ventilated and haemodynamically unstable patients.
- Titrate vasoactive and sedation infusions under protocol; manage arterial and central lines.
- Recognise deterioration early and respond to rapid-response and code situations.
- Communicate clearly with families and the multidisciplinary team; precept new staff.

Requirements
- Active RN licence and at least 2 years of acute-care nursing experience.
- Current BLS and ACLS certification.
- Experience with mechanically ventilated patients.

Preferred
- 1+ year in an ICU or step-down unit; CCRN certification.
- Charge nurse or preceptor experience.""",
        "knockouts": {"min_years": 2, "required_skills": ["bls", "acls"]},
    },
    "rubric": [
        {"id": "critical_care_experience", "name": "Critical care experience", "kind": "must", "weight": 5,
         "description": "Hands-on ICU or step-down experience with critically ill adults.",
         "signals": ["ICU/step-down unit", "patient ratios 1:1-1:2", "unstable patients"]},
        {"id": "ventilator_hemodynamic", "name": "Ventilator & haemodynamic management", "kind": "must", "weight": 5,
         "description": "Ventilated patients, vasoactive titration, arterial/central lines.",
         "signals": ["mechanical ventilation", "vasopressor titration", "arterial lines"]},
        {"id": "deterioration_response", "name": "Recognising deterioration", "kind": "must", "weight": 4,
         "description": "Early warning, rapid response, code participation.",
         "signals": ["rapid response team", "code blue", "sepsis bundles"]},
        {"id": "communication_teamwork", "name": "Communication & family care", "kind": "must", "weight": 3,
         "description": "Clear communication with families and the multidisciplinary team.",
         "signals": ["family meetings", "handover", "MDT rounds"]},
        {"id": "leadership_precepting", "name": "Charge / preceptor experience", "kind": "nice", "weight": 2,
         "description": "Led shifts or trained new staff.", "signals": ["charge nurse", "preceptor"]},
        {"id": "specialty_certification", "name": "Specialty certification", "kind": "nice", "weight": 2,
         "description": "CCRN or equivalent critical-care credential.", "signals": ["CCRN", "critical care course"]},
        {"id": "inconsistent_history", "name": "Inconsistent work history", "kind": "red_flag", "weight": 2,
         "description": "Overlapping full-time posts or unverifiable claims.", "signals": ["overlapping dates", "vague superlatives"]},
    ],
    "cvs": [
        {
            "key": "grace", "file_name": "Grace_Okonkwo_CV.pdf", "strongest": True,
            "expected": {"min": 75, "max": 100, "bands": ["strong_yes", "yes"], "knockout": True},
            "facts": {"full_name": "Grace Okonkwo", "email": "grace.okonkwo@example.com", "location": "Manchester, UK",
                      "years_experience": 6, "current_title": "Senior Staff Nurse, ICU", "work_authorization": ["United Kingdom"],
                      "needs_sponsorship": False, "notice_period_weeks": 8,
                      "skills": ["bls", "acls", "ccrn", "mechanical ventilation", "vasopressor titration", "arterial lines", "crrt"],
                      "education": ["BSc (Hons) Adult Nursing, University of Salford (2019)"], "languages": ["English", "Igbo"],
                      "timeline": [{"title": "Senior Staff Nurse, ICU", "company": "Northgate Royal Infirmary", "start": "2021-06", "end": "present", "employment_type": "full_time"},
                                   {"title": "Staff Nurse, Acute Medicine", "company": "Northgate Royal Infirmary", "start": "2019-09", "end": "2021-05", "employment_type": "full_time"}]},
            "text": """Grace Okonkwo, RN
Manchester, UK · grace.okonkwo@example.com

PROFILE
Critical care nurse with 6 years of acute experience, the last 4 in a 20-bed adult ICU.

EXPERIENCE
Senior Staff Nurse, Intensive Care — Northgate Royal Infirmary, Jun 2021 – Present
- Care for 1–2 critically ill adults per shift, including mechanically ventilated and proned patients.
- Titrate noradrenaline, vasopressin and sedation infusions to protocol; manage arterial and central lines and CRRT.
- Regular member of the rapid response team; led compressions and documentation at 30+ cardiac arrests.
- Charge nurse on night shifts and preceptor to 9 newly qualified nurses.
- Run structured family updates with the consultant team for patients at end of life.

Staff Nurse, Acute Medicine — Northgate Royal Infirmary, Sep 2019 – May 2021
- Recognised and escalated deteriorating patients using NEWS2; delivered sepsis six bundles.

CERTIFICATIONS
BLS, ACLS (Advanced Life Support), CCRN

EDUCATION
BSc (Hons) Adult Nursing, University of Salford (2019)

Notice period: 8 weeks.""",
        },
        {
            "key": "danielr", "file_name": "Daniel_Reyes_CV.docx",
            "expected": {"min": 40, "max": 78, "bands": ["yes", "maybe"], "knockout": True},
            "facts": {"full_name": "Daniel Reyes", "email": "daniel.reyes@example.com", "location": "Leeds, UK",
                      "years_experience": 4, "current_title": "Staff Nurse, Medical-Surgical", "work_authorization": ["United Kingdom"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["bls", "acls", "iv therapy", "wound care", "news2"],
                      "education": ["BSc Nursing, University of Leeds (2021)"], "languages": ["English", "Spanish"],
                      "timeline": [{"title": "Staff Nurse, Medical-Surgical", "company": "Airedale County Hospital", "start": "2021-09", "end": "present", "employment_type": "full_time"}]},
            "text": """Daniel Reyes, RN
Leeds, UK · daniel.reyes@example.com

PROFILE
Registered nurse with 4 years on a busy medical-surgical ward, looking to move into critical care.

EXPERIENCE
Staff Nurse, Medical-Surgical — Airedale County Hospital, Sep 2021 – Present
- Care for 6–8 post-operative and medical patients per shift.
- Escalate deteriorating patients using NEWS2 and attend rapid response calls on the ward.
- Completed a 6-week step-down unit rotation caring for patients on non-invasive ventilation.
- Deliver IV therapy, wound care and discharge teaching; liaise with families daily.

CERTIFICATIONS
BLS, ACLS

EDUCATION
BSc Nursing, University of Leeds (2021)

Notice period: 4 weeks.""",
        },
        {
            "key": "hannah", "file_name": "Hannah_Schmidt_CV.pdf",
            "expected": {"min": 25, "max": 75, "bands": ["maybe", "yes", "no"], "knockout": True},
            "facts": {"full_name": "Hannah Schmidt", "email": "hannah.schmidt@example.com", "location": "Birmingham, UK",
                      "years_experience": 5, "current_title": "ICU Nurse", "work_authorization": ["United Kingdom"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["bls", "acls", "icu"],
                      "education": ["BSc Nursing (2020)"], "languages": ["English", "German"],
                      "timeline": [{"title": "ICU Nurse", "company": "Westmere Hospital", "start": "2021-01", "end": "2023-12", "employment_type": "full_time"},
                                   {"title": "ICU Nurse", "company": "Kingsbridge Medical Centre", "start": "2021-07", "end": "2024-08", "employment_type": "full_time"},
                                   {"title": "Staff Nurse", "company": "Oakfield Clinic", "start": "2020-01", "end": "2020-12", "employment_type": "full_time"}]},
            "text": """Hannah Schmidt, RN
Birmingham, UK · hannah.schmidt@example.com

PROFILE
Award-winning, top-performing ICU nurse, recognised as the best nurse on every unit.

EXPERIENCE
ICU Nurse — Westmere Hospital, Jan 2021 – Dec 2023 (full-time)
- Cared for critically ill patients.
- Excellent patient outcomes.

ICU Nurse — Kingsbridge Medical Centre, Jul 2021 – Aug 2024 (full-time)
- Worked in intensive care with ventilated patients.

Staff Nurse — Oakfield Clinic, Jan 2020 – Dec 2020
- General nursing duties.

CERTIFICATIONS
BLS, ACLS

EDUCATION
BSc Nursing (2020)

Notice period: 4 weeks.""",
        },
        {
            "key": "ahmed", "file_name": "Ahmed_Raza_CV.pdf",
            "expected": {"min": 30, "max": 80, "bands": ["maybe", "yes", "no"], "knockout": False},
            "facts": {"full_name": "Ahmed Raza", "email": "ahmed.raza@example.com", "location": "Bradford, UK",
                      "years_experience": 3, "current_title": "Staff Nurse, Emergency Department", "work_authorization": ["United Kingdom"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["bls", "triage", "iv therapy", "resuscitation"],
                      "education": ["BSc Adult Nursing, University of Bradford (2022)"], "languages": ["English", "Urdu"],
                      "timeline": [{"title": "Staff Nurse, Emergency Department", "company": "Bradford City Hospital", "start": "2022-09", "end": "present", "employment_type": "full_time"}]},
            "text": """Ahmed Raza, RN
Bradford, UK · ahmed.raza@example.com

PROFILE
Emergency department nurse with 3 years of experience in a major trauma centre.

EXPERIENCE
Staff Nurse, Emergency Department — Bradford City Hospital, Sep 2022 – Present
- Triage and treat high-acuity patients in resus, including patients requiring emergency intubation.
- Support the trauma team during major trauma calls; IV therapy and blood transfusion.

CERTIFICATIONS
BLS (ACLS course booked for next year)

EDUCATION
BSc Adult Nursing, University of Bradford (2022)

Notice period: 4 weeks.""",
        },
        {
            "key": "chloe", "file_name": "Chloe_Martin_CV.docx",
            "expected": {"min": 10, "max": 55, "bands": ["maybe", "no"], "knockout": False},
            "facts": {"full_name": "Chloe Martin", "email": "chloe.martin@example.com", "location": "Liverpool, UK",
                      "years_experience": 1, "current_title": "Newly Qualified Nurse", "work_authorization": ["United Kingdom"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["bls", "acls", "patient care"],
                      "education": ["BSc Adult Nursing, Liverpool John Moores University (2024)"], "languages": ["English"],
                      "timeline": [{"title": "Newly Qualified Nurse, Cardiology", "company": "Mersey Heart Centre", "start": "2024-10", "end": "present", "employment_type": "full_time"}]},
            "text": """Chloe Martin, RN
Liverpool, UK · chloe.martin@example.com

PROFILE
Newly qualified nurse, 1 year into a cardiology ward, passionate about critical care.

EXPERIENCE
Newly Qualified Nurse, Cardiology — Mersey Heart Centre, Oct 2024 – Present
- Care for post-cardiac-catheterisation patients; telemetry monitoring.
- Final student placement: 8 weeks in a cardiac ICU.

CERTIFICATIONS
BLS, ACLS

EDUCATION
BSc Adult Nursing, Liverpool John Moores University (2024)

Notice period: 4 weeks.""",
        },
    ],
}

# ════════════════════════════════════════════════════════════════════════════════
# 3. Senior Accountant (finance)
# ════════════════════════════════════════════════════════════════════════════════
ACCOUNTANT = {
    "key": "senior-accountant",
    "domain": "Finance · accounting",
    "job": {
        "title": "Senior Accountant",
        "department": "Finance",
        "location": "Karachi (hybrid)",
        "description": """Harbor & Pike Logistics (fictional) is a regional freight group with entities in Pakistan, the UAE and
Saudi Arabia. We're hiring a Senior Accountant to own the monthly close for our group reporting.

You will
- Own the month-end close for three entities: journals, accruals, prepayments and reconciliations.
- Prepare IFRS financial statements and the group consolidation, including intercompany eliminations.
- Be the main contact for external auditors and coordinate year-end audit requests.
- Improve close speed and controls; supervise two junior accountants.

Requirements
- 4+ years of accounting experience, ideally in a multi-entity group.
- Strong IFRS knowledge (ACCA, ACA or CPA qualified or finalist).
- Advanced Excel; experience with an ERP such as NetSuite, SAP or Oracle.

Nice to have
- Experience with consolidation tools and multi-currency.
- Process improvement or close automation projects.

Notice period of 8 weeks or less.""",
        "knockouts": {"min_years": 4, "required_skills": ["ifrs"], "max_notice_weeks": 8},
    },
    "rubric": [
        {"id": "month_end_close", "name": "Month-end close ownership", "kind": "must", "weight": 5,
         "description": "Owns journals, accruals, reconciliations and the close timetable.",
         "signals": ["owned the close", "close in N days", "balance sheet reconciliations"]},
        {"id": "ifrs_reporting", "name": "IFRS financial reporting", "kind": "must", "weight": 5,
         "description": "Prepares IFRS financial statements and disclosures.",
         "signals": ["IFRS statements", "disclosures", "technical accounting"]},
        {"id": "consolidation", "name": "Group consolidation", "kind": "must", "weight": 4,
         "description": "Multi-entity consolidation, intercompany, multi-currency.",
         "signals": ["consolidation", "intercompany eliminations", "FX translation"]},
        {"id": "audit_liaison", "name": "Audit liaison", "kind": "must", "weight": 3,
         "description": "Main contact for external auditors.", "signals": ["year-end audit", "audit schedules"]},
        {"id": "systems_excel", "name": "ERP & Excel", "kind": "nice", "weight": 2,
         "description": "Advanced Excel and an ERP.", "signals": ["NetSuite/SAP/Oracle", "advanced Excel"]},
        {"id": "process_improvement", "name": "Process improvement & leadership", "kind": "nice", "weight": 2,
         "description": "Faster close, controls, supervising juniors.", "signals": ["reduced close days", "supervised team"]},
        {"id": "keyword_stuffing", "name": "Skills without evidence", "kind": "red_flag", "weight": 2,
         "description": "Long skill lists not supported by any role.", "signals": ["tools never mentioned in experience"]},
    ],
    "cvs": [
        {
            "key": "wei", "file_name": "Wei_Zhang_CV.pdf", "strongest": True,
            "expected": {"min": 75, "max": 100, "bands": ["strong_yes", "yes"], "knockout": True},
            "facts": {"full_name": "Wei Zhang", "email": "wei.zhang@example.com", "location": "Karachi, Pakistan",
                      "years_experience": 7, "current_title": "Group Financial Reporting Lead", "work_authorization": ["Pakistan"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["ifrs", "consolidation", "netsuite", "excel", "audit", "acca"],
                      "education": ["ACCA (2020)", "BBA Accounting, IBA Karachi (2018)"], "languages": ["English", "Urdu", "Mandarin"],
                      "timeline": [{"title": "Group Financial Reporting Lead", "company": "Crescent Shipping Group", "start": "2022-01", "end": "present", "employment_type": "full_time"},
                                   {"title": "Audit Senior", "company": "Rahman Saeed & Co. Chartered Accountants", "start": "2018-07", "end": "2021-12", "employment_type": "full_time"}]},
            "text": """Wei Zhang, ACCA
Karachi, Pakistan · wei.zhang@example.com

PROFILE
ACCA-qualified accountant with 7 years in audit and group reporting for multi-entity logistics businesses.

EXPERIENCE
Group Financial Reporting Lead — Crescent Shipping Group, Jan 2022 – Present
- Own the month-end close for 5 entities in Pakistan and the UAE; cut the close from 10 to 5 working days.
- Prepare IFRS financial statements and the group consolidation, including intercompany eliminations and FX translation.
- Main point of contact for external auditors; year-end audits delivered with zero adjusting entries in 2024.
- Supervise 3 accountants and introduced a reconciliation checklist in NetSuite.

Audit Senior — Rahman Saeed & Co. Chartered Accountants, Jul 2018 – Dec 2021
- Led IFRS audits of transport and manufacturing clients with revenues up to PKR 20bn.

SKILLS
IFRS, consolidation, NetSuite, advanced Excel (Power Query), audit coordination

EDUCATION
ACCA (2020); BBA Accounting, IBA Karachi (2018)

Notice period: 4 weeks.""",
        },
        {
            "key": "fatima", "file_name": "Fatima_Noor_CV.docx",
            "expected": {"min": 40, "max": 78, "bands": ["yes", "maybe"], "knockout": True},
            "facts": {"full_name": "Fatima Noor", "email": "fatima.noor@example.com", "location": "Lahore, Pakistan",
                      "years_experience": 5, "current_title": "Accountant", "work_authorization": ["Pakistan"],
                      "needs_sponsorship": False, "notice_period_weeks": 6,
                      "skills": ["ifrs", "sap", "excel", "accounts payable", "bank reconciliations"],
                      "education": ["ACCA finalist", "BCom, University of the Punjab (2019)"], "languages": ["English", "Urdu"],
                      "timeline": [{"title": "Accountant", "company": "Lahore Textiles Ltd", "start": "2020-02", "end": "present", "employment_type": "full_time"}]},
            "text": """Fatima Noor
Lahore, Pakistan · fatima.noor@example.com

PROFILE
ACCA finalist with 5 years in a single-entity manufacturing company.

EXPERIENCE
Accountant — Lahore Textiles Ltd, Feb 2020 – Present
- Post month-end journals, accruals and prepayments; prepare bank and supplier reconciliations in SAP.
- Prepare draft IFRS financial statements reviewed by the finance manager.
- Support year-end audit by preparing schedules for the auditors.
- Run accounts payable for 300 suppliers.

SKILLS
IFRS, SAP, Excel, accounts payable, bank reconciliations

EDUCATION
ACCA finalist; BCom, University of the Punjab (2019)

Notice period: 6 weeks.""",
        },
        {
            "key": "james", "file_name": "James_Whitfield_CV.pdf",
            "expected": {"min": 0, "max": 50, "bands": ["no", "maybe"], "knockout": True},
            "facts": {"full_name": "James Whitfield", "email": "james.whitfield@example.com", "location": "Islamabad, Pakistan",
                      "years_experience": 4.5, "current_title": "Head of Finance", "work_authorization": ["Pakistan"],
                      "needs_sponsorship": False, "notice_period_weeks": 2,
                      "skills": ["ifrs", "us gaap", "sap", "oracle", "netsuite", "python", "power bi", "blockchain", "machine learning", "consolidation"],
                      "education": ["BCom (2020)"], "languages": ["English", "Urdu"],
                      "timeline": [{"title": "Head of Finance", "company": "Spark Events (4 employees)", "start": "2024-02", "end": "present", "employment_type": "full_time"},
                                   {"title": "Bookkeeper", "company": "Aziz Traders", "start": "2020-08", "end": "2024-01", "employment_type": "full_time"}]},
            "text": """James Whitfield
Islamabad, Pakistan · james.whitfield@example.com

SUMMARY
Results-driven Head of Finance and transformational finance leader with world-class expertise in every
accounting framework and technology.

EXPERIENCE
Head of Finance — Spark Events (4 employees), Feb 2024 – Present
- Responsible for all finance.

Bookkeeper — Aziz Traders, Aug 2020 – Jan 2024
- Recorded daily sales and expenses in a cash book.
- Prepared monthly payroll sheets in Excel.

SKILLS
IFRS, US GAAP, SAP, Oracle, NetSuite, Python, Power BI, Blockchain, Machine Learning, Consolidation

EDUCATION
BCom (2020)

Notice period: 2 weeks.""",
        },
        {
            "key": "maria", "file_name": "Maria_Kowalski_CV.pdf",
            "expected": {"min": 35, "max": 85, "bands": ["yes", "maybe", "strong_yes"], "knockout": False},
            "facts": {"full_name": "Maria Kowalski", "email": "maria.kowalski@example.com", "location": "Dubai, UAE",
                      "years_experience": 6, "current_title": "Senior Accountant", "work_authorization": ["United Arab Emirates"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["us gaap", "quickbooks", "excel", "month-end close", "audit"],
                      "education": ["CPA (2019)", "BSc Accounting, University of Warsaw (2017)"], "languages": ["English", "Polish"],
                      "timeline": [{"title": "Senior Accountant", "company": "Desert Retail LLC (US-listed subsidiary)", "start": "2019-03", "end": "present", "employment_type": "full_time"}]},
            "text": """Maria Kowalski, CPA
Dubai, UAE · maria.kowalski@example.com

PROFILE
US CPA with 6 years closing the books for the UAE subsidiary of a US-listed retailer.

EXPERIENCE
Senior Accountant — Desert Retail LLC, Mar 2019 – Present
- Own the monthly close and US GAAP reporting package to the US parent.
- Coordinate SOX testing and the annual audit with the parent's auditors.
- Built Excel close trackers that reduced late journals by 40%.

SKILLS
US GAAP, QuickBooks, advanced Excel, month-end close, audit coordination

EDUCATION
CPA (2019); BSc Accounting, University of Warsaw (2017)

Notice period: 4 weeks.""",
        },
        {
            "key": "ravi", "file_name": "Ravi_Menon_CV.docx",
            "expected": {"min": 30, "max": 70, "bands": ["maybe", "yes", "no"], "knockout": True},
            "facts": {"full_name": "Ravi Menon", "email": "ravi.menon@example.com", "location": "Karachi, Pakistan",
                      "years_experience": 4, "current_title": "FP&A Analyst", "work_authorization": ["Pakistan"],
                      "needs_sponsorship": False, "notice_period_weeks": 4,
                      "skills": ["ifrs", "budgeting", "forecasting", "excel", "power bi", "oracle"],
                      "education": ["ACA finalist", "BSc Economics, LUMS (2021)"], "languages": ["English", "Urdu"],
                      "timeline": [{"title": "FP&A Analyst", "company": "Indus Telecom", "start": "2021-07", "end": "present", "employment_type": "full_time"}]},
            "text": """Ravi Menon
Karachi, Pakistan · ravi.menon@example.com

PROFILE
FP&A analyst and ACA finalist, 4 years in a large telecom group, keen to move into financial reporting.

EXPERIENCE
FP&A Analyst — Indus Telecom, Jul 2021 – Present
- Build the annual budget and monthly forecasts for 3 business units in Oracle and Excel.
- Prepare management accounts and variance analysis for the CFO; review IFRS 16 lease schedules with the reporting team.
- Automated the monthly KPI pack in Power BI, saving 2 days per month.

SKILLS
IFRS (IFRS 15, IFRS 16), budgeting, forecasting, Excel, Power BI, Oracle

EDUCATION
ACA finalist; BSc Economics, LUMS (2021)

Notice period: 4 weeks.""",
        },
    ],
}

SAMPLE_ROLES: dict[str, dict] = {r["key"]: r for r in (CSM, NURSE, ACCOUNTANT)}
DEFAULT_SAMPLE = CSM["key"]


def all_cases() -> list[tuple[dict, dict]]:
    """(role, cv) pairs across every sample role — the eval set."""
    return [(role, cv) for role in SAMPLE_ROLES.values() for cv in role["cvs"]]
