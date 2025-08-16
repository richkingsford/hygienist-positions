import os
from datetime import datetime
from typing import List, Dict, Any
from flask import Flask, request, session, redirect, url_for, render_template_string, jsonify, abort

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET_KEY", "dev-secret-key-change-me")

# Allow embedding in iframe and permissive CORS for this demo environment
@app.after_request
def add_headers(resp):
    resp.headers['X-Frame-Options'] = 'ALLOWALL'
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    resp.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    return resp

# In-memory state (placeholder persistence)
STATE: Dict[str, Any] = {
    "dentist_settings": {
        "office_name": "Lehi Smiles (Demo)",
        # Custom placeholder office address (edit in Settings)
        "office_address": "123 Placeholder Way, Lehi, UT 84043",
        # Example temp addresses around 84043 for demo (not used for jobs, just references)
        "temp_addresses": [
            "200 N 100 E, Lehi, UT 84043",
            "3200 N Triumph Blvd, Lehi, UT 84043",
            "1550 E State St, Lehi, UT 84043",
            "765 E 700 N, Lehi, UT 84043",
            "101 N 1200 E, Lehi, UT 84043",
        ],
        # Two price points the dentist can choose from per post
        "rate_regular": 52.00,
        "rate_premium": 62.00,
        # Four start/end combinations (strings for simplicity)
        "time_slots": [
            {"label": "Option 1", "start": "7:30 AM", "end": "4:00 PM"},
            {"label": "Option 2", "start": "8:00 AM", "end": "5:00 PM"},
            {"label": "Option 3", "start": "8:00 AM", "end": "12:00 PM"},
            {"label": "Option 4", "start": "12:30 PM", "end": "5:00 PM"},
        ],
        # Office overview including equipment ages
        "office_overview": (
            "3 operatories; A-dec chairs (2018), Cavitron (2020), digital X-ray sensors (2019), "
            "iTero scanner (2021). Eaglesoft. Friendly team of 6."
        ),
    },
    # 5 popular templates that utilize the dentist preferences
    "popular_templates": [
        {
            "key": "single_morning",
            "title": "Single Op Morning Fill-In",
            "default_time_slot": 2,  # Option 3: 8:00 AM - 12:00 PM
            "anesthesia": False,
            "laser": False,
            "hygiene_mode": "single",
        },
        {
            "key": "full_day_single",
            "title": "Full-Day Single Hygienist",
            "default_time_slot": 1,  # Option 2
            "anesthesia": False,
            "laser": False,
            "hygiene_mode": "single",
        },
        {
            "key": "double_hygiene",
            "title": "Double Hygiene Day",
            "default_time_slot": 0,  # Option 1
            "anesthesia": False,
            "laser": False,
            "hygiene_mode": "double",
        },
        {
            "key": "srp_anesthesia",
            "title": "SRP/Perio Focus (Anesthesia)",
            "default_time_slot": 1,  # Option 2
            "anesthesia": True,
            "laser": False,
            "hygiene_mode": "single",
        },
        {
            "key": "laser_afternoon",
            "title": "Laser & Sealants Afternoon",
            "default_time_slot": 3,  # Option 4
            "anesthesia": False,
            "laser": True,
            "hygiene_mode": "single",
        },
    ],
    "jobs": {},  # id -> job dict
    "next_job_id": 1,
}

# Utility

def current_role():
    return session.get("role")


def require_role(role: str):
    if current_role() != role:
        return redirect(url_for('landing'))


# Landing
@app.route('/')
def landing():
    return render_template_string(LAYOUT_HTML, content=render_template_string(LANDING_HTML))


# Placeholder login (including a faux Google login option)
@app.route('/login/<role>')
def login(role):
    if role not in ('dentist', 'hygienist'):
        abort(404)
    session['role'] = role
    session['name'] = f"Demo-{role.title()}"
    dest = 'dentist_dashboard' if role == 'dentist' else 'browse_jobs'
    return redirect(url_for(dest))


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('landing'))


# Dentist Views
@app.route('/dentist')
def dentist_dashboard():
    if current_role() != 'dentist':
        # non-dentists can still view, but encourage login
        pass
    s = STATE['dentist_settings']
    jobs = list(STATE['jobs'].values())
    return render_template_string(
        LAYOUT_HTML,
        content=render_template_string(
            DENTIST_DASH_HTML,
            settings=s,
            templates=STATE['popular_templates'],
            jobs=sorted(jobs, key=lambda j: j['created_at'], reverse=True),
        ),
    )


@app.route('/dentist/save_settings', methods=['POST'])
def save_settings():
    s = STATE['dentist_settings']
    s['office_name'] = request.form.get('office_name', s['office_name'])
    s['office_address'] = request.form.get('office_address', s['office_address'])
    s['office_overview'] = request.form.get('office_overview', s['office_overview'])
    try:
        s['rate_regular'] = float(request.form.get('rate_regular', s['rate_regular']))
        s['rate_premium'] = float(request.form.get('rate_premium', s['rate_premium']))
    except ValueError:
        pass

    # Update four time slots
    new_slots = []
    for i in range(4):
        start = request.form.get(f'time_{i}_start', s['time_slots'][i]['start'])
        end = request.form.get(f'time_{i}_end', s['time_slots'][i]['end'])
        new_slots.append({"label": f"Option {i+1}", "start": start, "end": end})
    s['time_slots'] = new_slots

    return redirect(url_for('dentist_dashboard'))


@app.route('/dentist/template/<key>')
def use_template(key):
    tmpl = next((t for t in STATE['popular_templates'] if t['key'] == key), None)
    if not tmpl:
        abort(404)
    s = STATE['dentist_settings']
    return render_template_string(
        LAYOUT_HTML,
        content=render_template_string(
            CREATE_FROM_TEMPLATE_HTML,
            t=tmpl,
            settings=s,
            time_slots=s['time_slots'],
        ),
    )


@app.route('/dentist/create_job', methods=['POST'])
def create_job():
    s = STATE['dentist_settings']
    job_id = STATE['next_job_id']
    STATE['next_job_id'] += 1

    rate_choice = request.form.get('rate_choice', 'regular')
    rate = s['rate_regular'] if rate_choice == 'regular' else s['rate_premium']

    ts_index = int(request.form.get('time_slot_index', 0))
    ts = s['time_slots'][ts_index]

    job = {
        'id': job_id,
        'title': request.form.get('title', 'Hygienist Shift'),
        'office_name': s['office_name'],
        'office_address': request.form.get('location', s['office_address']),
        'overview': s['office_overview'],
        'rate_hour': float(request.form.get('rate_hour', rate)),
        'anesthesia': request.form.get('anesthesia') == 'on',
        'laser': request.form.get('laser') == 'on',
        'hygiene_mode': request.form.get('hygiene_mode', 'single'),
        'start_time': ts['start'],
        'end_time': ts['end'],
        'created_at': datetime.utcnow(),
        'status': 'open',  # open -> accepted -> booked
        'applicants': [],
        'accepted_by': None,
    }
    STATE['jobs'][job_id] = job
    return redirect(url_for('dentist_dashboard'))


# Hygienist Views
@app.route('/jobs')
def browse_jobs():
    jobs = list(STATE['jobs'].values())
    return render_template_string(
        LAYOUT_HTML,
        content=render_template_string(BROWSE_JOBS_HTML, jobs=sorted(jobs, key=lambda j: j['created_at'], reverse=True)),
    )


@app.route('/apply/<int:job_id>', methods=['POST'])
def apply_job(job_id):
    job = STATE['jobs'].get(job_id)
    if not job:
        abort(404)
    name = session.get('name', 'Anonymous Temp')
    role = session.get('role')
    if role != 'hygienist':
        return redirect(url_for('landing'))
    if job['status'] != 'open':
        return redirect(url_for('browse_jobs'))
    if name not in job['applicants']:
        job['applicants'].append(name)
    job['status'] = 'accepted'
    job['accepted_by'] = name
    return redirect(url_for('checkout', job_id=job_id))


# Placeholder payment flow
@app.route('/checkout/<int:job_id>')
def checkout(job_id):
    job = STATE['jobs'].get(job_id)
    if not job:
        abort(404)
    return render_template_string(
        LAYOUT_HTML,
        content=render_template_string(CHECKOUT_HTML, job=job),
    )


@app.route('/pay/<int:job_id>', methods=['POST'])
def pay(job_id):
    job = STATE['jobs'].get(job_id)
    if not job:
        abort(404)
    # Simulate payment success
    job['status'] = 'booked'
    return redirect(url_for('browse_jobs'))


# --------------- HTML Templates (inline for simplicity) ---------------

LAYOUT_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Hygienist Temp Aggregator (Demo)</title>
  <style>
    body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif; margin: 0; background: #f6f7f9; color: #222; }
    header { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; background: white; border-bottom: 1px solid #e6e8ec; position: sticky; top: 0; }
    a { color: #0066cc; text-decoration: none; }
    a:hover { text-decoration: underline; }
    .container { max-width: 1100px; margin: 0 auto; padding: 16px; }
    .card { background: white; border: 1px solid #e6e8ec; border-radius: 8px; padding: 16px; margin: 12px 0; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }
    .btn { display: inline-block; padding: 8px 12px; background: #0a66ff; color: white; border-radius: 6px; border: none; cursor: pointer; }
    .btn.secondary { background: #64748b; }
    .btn.warn { background: #f59e0b; }
    .btn.success { background: #10b981; }
    label { display: block; font-size: 12px; color: #555; margin-top: 8px; }
    input[type=text], input[type=number], textarea, select { width: 100%; padding: 8px; border: 1px solid #cbd5e1; border-radius: 6px; box-sizing: border-box; }
    textarea { min-height: 80px; }
    .row { display: flex; gap: 8px; }
    .row > * { flex: 1; }
    .tag { display: inline-block; padding: 2px 8px; border-radius: 999px; background: #eef2ff; color: #3730a3; font-size: 12px; margin-right: 6px; }
    .meta { color: #6b7280; font-size: 12px; }
  </style>
</head>
<body>
  <header>
    <div>
      <a href="/">Hygienist Temp Aggregator</a>
    </div>
    <nav>
      <a href="/jobs">Jobs</a>
      <span> · </span>
      <a href="/dentist">Dentist</a>
      <span> · </span>
      {% if session.get('role') %}
        <span class="meta">Logged in as {{ session.get('name') }} ({{ session.get('role') }})</span>
        <span> · </span>
        <a href="/logout">Logout</a>
      {% else %}
        <a href="/login/dentist">Login as Dentist</a>
        <span> · </span>
        <a href="/login/hygienist">Login as Hygienist</a>
        <span> · </span>
        <a href="/login/hygienist">Login with Google (placeholder)</a>
      {% endif %}
    </nav>
  </header>
  <div class="container">{{ content|safe }}</div>
</body>
</html>
"""

LANDING_HTML = """
<div class="card">
  <h2>Welcome</h2>
  <p>Connect dental offices with hygienist temps around 84043. This demo has placeholder login and payment.</p>
  <div class="row">
    <a class="btn" href="/login/dentist">Continue as Dentist</a>
    <a class="btn secondary" href="/login/hygienist">Continue as Hygienist</a>
  </div>
</div>
"""

DENTIST_DASH_HTML = """
<div class="card">
  <h2>Dentist Settings</h2>
  <form method="post" action="/dentist/save_settings">
    <div class="row">
      <div>
        <label>Office Name</label>
        <input type="text" name="office_name" value="{{ settings.office_name }}">
      </div>
      <div>
        <label>Office Address (placeholder used by templates)</label>
        <input type="text" name="office_address" value="{{ settings.office_address }}">
      </div>
    </div>
    <label>Office Overview (equipment ages, etc.)</label>
    <textarea name="office_overview">{{ settings.office_overview }}</textarea>

    <div class="row">
      <div>
        <label>Rate (Regular) $/hr</label>
        <input type="number" step="0.01" name="rate_regular" value="{{ '%.2f'|format(settings.rate_regular) }}">
      </div>
      <div>
        <label>Rate (Premium) $/hr</label>
        <input type="number" step="0.01" name="rate_premium" value="{{ '%.2f'|format(settings.rate_premium) }}">
      </div>
    </div>

    <h3>Start/End Time Options</h3>
    {% for i in range(4) %}
      <div class="row">
        <div>
          <label>Option {{ i+1 }} Start</label>
          <input type="text" name="time_{{ i }}_start" value="{{ settings.time_slots[i].start }}">
        </div>
        <div>
          <label>Option {{ i+1 }} End</label>
          <input type="text" name="time_{{ i }}_end" value="{{ settings.time_slots[i].end }}">
        </div>
      </div>
    {% endfor %}
    <br>
    <button class="btn" type="submit">Save Settings</button>
  </form>
</div>

<div class="card">
  <h2>Popular Templates</h2>
  <div class="grid">
    {% for t in templates %}
      <div class="card">
        <h3 style="margin-top:0;">{{ t.title }}</h3>
        {% set slot = settings.time_slots[t.default_time_slot] %}
        <div class="meta">Uses your office address and time option defaults</div>
        <div style="margin:6px 0;">
          <div><b>Time:</b> {{ slot.start }} - {{ slot.end }}</div>
          <div><b>Location:</b> {{ settings.office_address }}</div>
          <div><b>Rate:</b> ${{ '%.2f'|format(settings.rate_regular) }}/hr (Regular) or ${{ '%.2f'|format(settings.rate_premium) }}/hr (Premium)</div>
        </div>
        <div style="margin:8px 0;">
          {% if t.hygiene_mode == 'double' %}<span class="tag">Double Hygiene</span>{% else %}<span class="tag">Single Hygiene</span>{% endif %}
          {% if t.anesthesia %}<span class="tag">Anesthesia</span>{% endif %}
          {% if t.laser %}<span class="tag">Laser</span>{% endif %}
        </div>
        <a class="btn" href="/dentist/template/{{ t.key }}">Use Template</a>
      </div>
    {% endfor %}
  </div>
</div>

<div class="card">
  <h2>Your Posted Jobs</h2>
  {% if jobs %}
    {% for j in jobs %}
      <div class="card">
        <b>{{ j.title }}</b>
        <div class="meta">{{ j.office_name }} · {{ j.office_address }}</div>
        <div>{{ j.start_time }} - {{ j.end_time }} · ${{ '%.2f'|format(j.rate_hour) }}/hr</div>
        <div>
          {% if j.hygiene_mode == 'double' %}<span class="tag">Double</span>{% else %}<span class="tag">Single</span>{% endif %}
          {% if j.anesthesia %}<span class="tag">Anesthesia</span>{% endif %}
          {% if j.laser %}<span class="tag">Laser</span>{% endif %}
          <span class="tag">Status: {{ j.status }}</span>
        </div>
        {% if j.applicants %}
          <div class="meta">Applicants: {{ j.applicants|join(', ') }}</div>
        {% endif %}
      </div>
    {% endfor %}
  {% else %}
    <div class="meta">No jobs yet. Use a template above to post quickly.</div>
  {% endif %}
</div>
"""

CREATE_FROM_TEMPLATE_HTML = """
<div class="card">
  <h2>Create Job from Template: {{ t.title }}</h2>
  <form method="post" action="/dentist/create_job">
    <label>Title</label>
    <input type="text" name="title" value="{{ t.title }}">

    <div class="row">
      <div>
        <label>Location (uses your placeholder address by default)</label>
        <input type="text" name="location" value="{{ settings.office_address }}">
      </div>
      <div>
        <label>Pay Rate</label>
        <div class="meta" style="padding:8px 0;">Set by price point below (Regular or Premium)</div>
      </div>
    </div>

    <label>Time Option</label>
    <select name="time_slot_index">
      {% for slot in time_slots %}
        {% set i = loop.index0 %}
        <option value="{{ i }}" {% if i == t.default_time_slot %}selected{% endif %}>
          {{ slot.label }} — {{ slot.start }} to {{ slot.end }}
        </option>
      {% endfor %}
    </select>

    <div class="row">
      <div>
        <label>Price Point</label>
        <select name="rate_choice">
          <option value="regular" selected>Regular (${{ '%.2f'|format(settings.rate_regular) }}/hr)</option>
          <option value="premium">Premium (${{ '%.2f'|format(settings.rate_premium) }}/hr)</option>
        </select>
      </div>
      <div>
        <label>Hygiene Mode</label>
        <select name="hygiene_mode">
          <option value="single" {% if t.hygiene_mode=='single' %}selected{% endif %}>Single</option>
          <option value="double" {% if t.hygiene_mode=='double' %}selected{% endif %}>Double</option>
        </select>
      </div>
    </div>

    <div class="row">
      <div>
        <label><input type="checkbox" name="anesthesia" {% if t.anesthesia %}checked{% endif %}> Hygienist administers anesthesia</label>
      </div>
      <div>
        <label><input type="checkbox" name="laser" {% if t.laser %}checked{% endif %}> Laser certified</label>
      </div>
    </div>

    <br>
    <button class="btn" type="submit">Publish Job</button>
    <a class="btn secondary" href="/dentist">Cancel</a>
  </form>
</div>
"""

BROWSE_JOBS_HTML = """
<div class="card">
  <h2>Available Hygienist Shifts</h2>
  {% if not jobs %}
    <div class="meta">No jobs posted yet. Check back soon.</div>
  {% endif %}
  {% for j in jobs %}
    <div class="card">
      <div class="row">
        <div style="flex:2;">
          <b>{{ j.title }}</b>
          <div class="meta">{{ j.office_name }} · {{ j.office_address }}</div>
          <div>{{ j.start_time }} - {{ j.end_time }} · ${{ '%.2f'|format(j.rate_hour) }}/hr</div>
          <div>{{ j.overview }}</div>
          <div style="margin-top:6px;">
            {% if j.hygiene_mode == 'double' %}<span class="tag">Double</span>{% else %}<span class="tag">Single</span>{% endif %}
            {% if j.anesthesia %}<span class="tag">Anesthesia</span>{% endif %}
            {% if j.laser %}<span class="tag">Laser</span>{% endif %}
            <span class="tag">Status: {{ j.status }}</span>
          </div>
        </div>
        <div style="text-align:right; min-width: 160px;">
          {% if j.status == 'open' %}
            <form method="post" action="/apply/{{ j.id }}">
              <button class="btn" type="submit">Apply</button>
            </form>
          {% elif j.status == 'accepted' %}
            <a class="btn warn" href="/checkout/{{ j.id }}">Proceed to Payment</a>
          {% else %}
            <span class="meta">Booked</span>
          {% endif %}
        </div>
      </div>
    </div>
  {% endfor %}
</div>
"""

CHECKOUT_HTML = """
<div class="card">
  <h2>Checkout (Placeholder)</h2>
  <p>You're booking: <b>{{ job.title }}</b></p>
  <p>{{ job.office_name }} — {{ job.office_address }}</p>
  <p>{{ job.start_time }} to {{ job.end_time }}</p>
  <p>Rate: ${{ '%.2f'|format(job.rate_hour) }}/hr</p>

  <div class="card" style="background:#f8fafc;">
    <h3 style="margin-top:0;">Test Payment Method</h3>
    <p>Visa •••• 4242 (TEST). No real charges will be made.</p>
    <form method="post" action="/pay/{{ job.id }}">
      <button class="btn success" type="submit">Confirm Payment (Placeholder)</button>
      <a class="btn secondary" href="/jobs">Cancel</a>
    </form>
  </div>
</div>
"""

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '12000'))
    app.run(host='0.0.0.0', port=port, debug=False)
