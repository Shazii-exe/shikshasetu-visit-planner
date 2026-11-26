# ShikshaSetu Visit Planner

A demo for the Veltris Vertical AI Academy case study, Challenge A.

A non-profit has 5 field workers who can make 100 home visits a week. Many more children miss school than that. This tool helps decide **which children get a home visit first**, and keeps a person in charge of every decision.

All data is **synthetic** (made up). No real child or school is in it.

## Run it

```
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 in your browser.

Run the tests:

```
python -m pytest
```

Press **Reset demo** (top right) at any time to wipe approvals, visits and checks and start fresh.

## How the code is built

Think of the app as a kitchen.

| File | What it is | In kitchen words |
|---|---|---|
| `data.py` | The 10 schools, 12 children, and the money and worker numbers. | The pantry. The ingredients never change. |
| `scoring.py` | Every sum and every rule. No web code, no database. | The recipe book. |
| `db.py` | A small SQLite file that remembers approvals, visits, 4-week checks and settings. | The notebook on the fridge. |
| `app.py` | The Flask web routes. It reads the pantry and the notebook, asks the recipe book for answers, and shows them. | The waiter. It carries food but never cooks. |
| `templates/` | The HTML pages (Jinja). | The plates. |
| `chibi.py` | The chibi characters and sidebar icons, drawn as small SVG pictures. No data, no maths. | The stickers on the menu. |
| `static/` | `style.css` for the parts, `motion.css` for animation, `theme.css` for the bright look (three colours: blue, sunny yellow, mint green) and the left sidebar, and a small JS file. | The table decoration. |
| `tests/` | pytest checks that the recipe gives the exact numbers from the case study. | The taste test. |

Important rule: **all maths lives in `scoring.py`**. Even the live sliders on the Settings page ask the server, and the server asks `scoring.py`. The JavaScript only moves things on screen.

### Pages

| Step | Page | Who sees it |
|---|---|---|
| Start | Home (hero, this week's numbers, top 4, the method) | Everyone |
| 1 Share visits | Schools overview (tap a school to open it) | Both |
| 1 Share visits | One school: coordinator sees children to decide on; field worker sees their approved visits there | Both |
| 2 Rank children | Ranking (the main page) | Coordinator |
| 3 Decide and visit | Approvals | Coordinator |
| 3 Decide and visit | My visit list, Log a visit | Field worker |
| 4 Review | Visit log (with CSV download) | Coordinator |
| 4 Review | Rethink and follow-up | Coordinator |
| 4 Review | Settings and fairness | Coordinator |
| Help | How it works | Everyone |

The role switch at the top is saved in the browser session. The sidebar on the left changes with the role. On a phone it slides in from the menu button.

## The formulas, explained simply

### Step 1: Share the 100 visits across schools

Some schools lose more school days than others. They should get more visits.

**Days missed** for a school:

```
days missed = students enrolled x (100 - attendance) / 100
```

Example: School 5 has 100 students and 65% attendance. So 35% of the time a child is missing. 100 x 35 / 100 = **35 days missed** every school day.

**Fair share** of the 100 visits:

```
fair share = 100 x this school's days missed / all schools' days missed added up
```

All 10 schools together lose 260.7 days. School 5 gets 100 x 35 / 260.7 = 13.43 visits.

But you cannot make 0.43 of a visit. So we use the **largest remainder method**:

1. Every school first gets the whole number part (School 5 gets 13).
2. Add those up. They make 95, so 5 visits are left over.
3. Give the 5 spare visits, one each, to the 5 schools with the biggest leftover bit (the part after the dot).

Like sharing sweets: everyone gets their whole sweets first, then the spare sweets go to whoever was closest to getting one more.

Result for schools 1 to 10: **7, 9, 10, 10, 13, 6, 14, 9, 10, 12**. Exactly 100. A test checks this.

### Step 2: Risk score for each child (0 to 100)

Four things add points. More points means we are more worried.

```
score = 50 x (100 - attendance) / 100            attendance part, up to 50
      + 25 x (100 - last test score) / 100       test score part, up to 25
      + 15 x smaller of (distance / 10, 1)       distance part, up to 15
      + 10 if the child was never visited         never visited part, 0 or 10
```

- **Attendance (50 points max):** a child who comes 44% of the time misses 56%. 50 x 56 / 100 = 28 points.
- **Test score (25 max):** a score of 48 means 52 points of "room to grow". 25 x 52 / 100 = 13 points.
- **Distance (15 max):** 6 km out of a cap of 10 km is 0.6. 15 x 0.6 = 9 points. Living 10 km or further gets the full 15, no more.
- **Never visited (10):** nobody has checked on this child yet, so they get 10 points. Anyone visited before gets 0.

ST012 adds up to 28 + 13 + 9 + 10 = **60.0**.

**Rounding.** We use exact decimal numbers, then round "half up" to one decimal, like at school. ST004 is exactly 52.25, so it shows as **52.3**. (Normal computer numbers would store 52.25 as 52.2499999 and round it the wrong way. That is why we use Python's `Decimal`.)

**Groups:**

| Group | Points |
|---|---|
| High | 50 or more |
| Medium | 35 to 49.9 |
| Low | under 35 |

The 12 sample scores: ST012 60.0, ST009 59.8, ST007 57.0, ST004 52.3, ST006 40.0, ST002 38.5, ST003 37.8, ST011 37.5, ST010 36.5, ST005 26.3, ST008 21.3, ST001 21.0. Tests check every one.

### Step 3: What to do with each child

The rules are checked in this order. The first one that fits wins.

1. **Rethink review:** 2 or more visits already AND attendance still under 50%. Visits are not working, so we do not send a third one. A person reviews why. (ST009 and ST004.)
2. **Learning support:** attendance 75% or more AND last score under 50. The child comes to school but struggles. They need help in class, not at home. (Nobody in the sample.)
3. **Monitor:** the child is in the Low group. Keep watching.
4. **Cooldown:** the child was visited in the last 28 days. Wait before going again.
5. **Visit queue:** everyone else. A coordinator must press **Approve** before any visit happens.

### Quota line

On the Ranking page, pick one school. The tool counts queued children from the top. Where the school's quota runs out, it draws a line. Children below the line wait. In this small sample, every school has more visits than queued children, so the page says so honestly instead of drawing a fake line.

### Stability test

Are our weights a lucky guess? We try 5 different weight sets and look at the top 4 each time:

| Set | Attendance / Score / Distance / Never |
|---|---|
| Baseline | 50 / 25 / 15 / 10 |
| Attendance-heavy | 60 / 20 / 10 / 10 |
| Score-heavy | 40 / 35 / 15 / 10 |
| No distance | 55 / 30 / 0 / 15 |
| Equal | 25 / 25 / 25 / 25 |

What the code actually finds: **ST012, ST009 and ST007 are in the top 4 every time.** ST004 is in the top 4 in 4 of 5 runs. With Equal weights it drops out and ST003 comes in. The app shows this as it is.

### Fairness check

Distance gives extra points to children far away. That could be fair (they are more cut off) or unfair (it pushes near children down). So we compare the ranking with the distance weight at 0 (the other three weights scaled up so they still add to 100). The top 4 and the risk groups do not change. A few Medium children swap places (for example ST003 moves up 2 and ST006 moves down 2). The Settings page lists every move.

**No protected attributes** such as caste, religion or gender are stored or used anywhere.

### Follow-up

Four weeks after a visit, the coordinator types the child's new attendance. The app shows the change, for example "44% to 61% (up 17 points)", and uses the new number in the ranking. The **Simulate 4 weeks later** button moves the demo clock forward 28 days so you can try this right away.

### Money

Every visit costs Rs 250. The weekly budget is Rs 25,000 (100 visits). The Schools page shows spent and left for the current week.

## Motion and accessibility

Cards fade in as you scroll, numbers count up, bars sweep in, and the live ranking rows slide to their new places. If your computer is set to **reduce motion**, all of this is turned off and everything shows straight away.

Buttons are real buttons and at least 44px tall. Every input has a label. Text contrast is at least 4.5 to 1. Colour is never the only signal: groups also say "High", "Medium" or "Low" in words, and every bar also lists its numbers in text.
