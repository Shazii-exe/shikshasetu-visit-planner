"""Demo data, synthetic. Taken from the case study (Veltris Vertical AI Academy, Challenge A).

Nothing here is a real child or a real school.
"""

# id, enrolled students, attendance percent
SCHOOLS = [
    {"id": 1, "enrolled": 100, "attendance": 82},
    {"id": 2, "enrolled": 95, "attendance": 76},
    {"id": 3, "enrolled": 90, "attendance": 72},
    {"id": 4, "enrolled": 85, "attendance": 68},
    {"id": 5, "enrolled": 100, "attendance": 65},
    {"id": 6, "enrolled": 80, "attendance": 80},
    {"id": 7, "enrolled": 90, "attendance": 61},
    {"id": 8, "enrolled": 85, "attendance": 74},
    {"id": 9, "enrolled": 90, "attendance": 70},
    {"id": 10, "enrolled": 85, "attendance": 62},
]

# id, school, attendance percent, previous test score, distance in km, past home visits
STUDENTS = [
    {"id": "ST001", "school": 1, "attendance": 92, "prev_score": 78, "distance_km": 1, "past_visits": 0},
    {"id": "ST002", "school": 1, "attendance": 54, "prev_score": 62, "distance_km": 4, "past_visits": 1},
    {"id": "ST003", "school": 2, "attendance": 68, "prev_score": 71, "distance_km": 3, "past_visits": 0},
    {"id": "ST004", "school": 3, "attendance": 41, "prev_score": 45, "distance_km": 6, "past_visits": 2},
    {"id": "ST005", "school": 3, "attendance": 83, "prev_score": 81, "distance_km": 2, "past_visits": 0},
    {"id": "ST006", "school": 4, "attendance": 59, "prev_score": 52, "distance_km": 5, "past_visits": 1},
    {"id": "ST007", "school": 5, "attendance": 48, "prev_score": 58, "distance_km": 7, "past_visits": 0},
    {"id": "ST008", "school": 6, "attendance": 88, "prev_score": 85, "distance_km": 1, "past_visits": 0},
    {"id": "ST009", "school": 7, "attendance": 35, "prev_score": 39, "distance_km": 8, "past_visits": 2},
    {"id": "ST010", "school": 8, "attendance": 72, "prev_score": 68, "distance_km": 3, "past_visits": 0},
    {"id": "ST011", "school": 9, "attendance": 57, "prev_score": 60, "distance_km": 4, "past_visits": 1},
    {"id": "ST012", "school": 10, "attendance": 44, "prev_score": 48, "distance_km": 6, "past_visits": 0},
]

WORKERS = 5
VISITS_PER_WORKER_PER_DAY = 4
WORK_DAYS_PER_WEEK = 5
VISITS_PER_DAY = WORKERS * VISITS_PER_WORKER_PER_DAY  # 20
WEEKLY_VISITS = VISITS_PER_DAY * WORK_DAYS_PER_WEEK  # 100
COST_PER_VISIT = 250  # rupees
WEEKLY_BUDGET = 25000  # rupees

REASON_CODES = [
    ("illness", "Illness"),
    ("work", "Work or earning"),
    ("caring", "Caring for family"),
    ("transport", "Transport or distance"),
    ("migration", "Migration"),
    ("school", "School-related"),
    ("other", "Other"),
]

ACTIONS_TAKEN = [
    "Talked with parent or guardian",
    "Talked with the child",
    "Linked family to school teacher",
    "Linked family to a support scheme",
    "Left a note, will try again",
    "Other",
]
