import sqlite3
import os
import time

DB_PATH = "caspian.db"

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        description TEXT NOT NULL,
        author TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        status TEXT NOT NULL,
        status_color TEXT NOT NULL,
        image_url TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS telemetry_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mmsi INTEGER NOT NULL,
        vessel_name TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        speed_knots REAL NOT NULL,
        course INTEGER NOT NULL,
        ais_online INTEGER NOT NULL,
        dark_ship_detected INTEGER NOT NULL,
        geofence_violation INTEGER NOT NULL,
        timestamp INTEGER NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sar_ml_detections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sample_id TEXT NOT NULL,
        location_name TEXT NOT NULL,
        spill_area_sqkm REAL NOT NULL,
        volume_tons REAL NOT NULL,
        threat_level TEXT NOT NULL,
        confidence_percent REAL NOT NULL,
        coordinates TEXT NOT NULL,
        timestamp TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS quiz_bank (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT NOT NULL,
        option_0 TEXT NOT NULL,
        option_1 TEXT NOT NULL,
        option_2 TEXT NOT NULL,
        option_3 TEXT NOT NULL,
        correct_idx INTEGER NOT NULL,
        explanation TEXT NOT NULL
    )
    """)

    cursor.execute("SELECT COUNT(*) FROM reports")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
        INSERT INTO reports (title, category, latitude, longitude, description, author, timestamp, status, status_color, image_url)
        VALUES 
        ('Нефтяная пленка возле Тюленевского острова', 'Нефтяной разлив', 44.4833, 50.2500, 'Замечена темная маслянистая пленка шириной около 150 метров, протяженностью вдоль дикого пляжа. Сильный запах нефтепродуктов.', 'Марат К.', '2026-08-05 16:30', 'Проверяется инспекцией', 'warning', 'images/oil_spill.jpg'),
        ('Брошенные браконьерские сети с тюленем', 'Браконьерство / Сети', 43.8500, 51.0500, 'Обнаружены затонувшие пластиковые сети в 3 милях от порта Актау. В сетях запутался каспийский тюлень.', 'Ерлан С. (Капитан)', '2026-08-06 09:15', 'Выслана группа спасения', 'danger', 'images/poaching_nets.jpg'),
        ('Сброс пластикового мусора на побережье Актау', 'Сброс мусора', 43.6520, 51.3171, 'Скопление пластиковых бутылок и канистр на берегу моря.', 'Данияр Т.', '2026-08-06 14:20', 'Принято в обработку', 'info', 'images/plastic_trash.jpg')
        """)

    cursor.execute("SELECT COUNT(*) FROM quiz_bank")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
        INSERT INTO quiz_bank (question, option_0, option_1, option_2, option_3, correct_idx, explanation)
        VALUES 
        ('На сколько процентов сократилась популяция каспийского тюленя за последний век?', 'Около 25%', 'Около 50%', 'Около 90%', 'Популяция увеличилась', 2, 'С начала XX века популяция каспийского тюленя сократилась с ~1 млн до ~100 тыс. особей (на 90%). Вид занесен в Красную книгу МСОП.'),
        ('Какое главное преимущество метода Dark Spot Detection по снимкам Sentinel-1 (SAR)?', 'SAR видит сквозь воду до дна', 'SAR радар работает ночью и сквозь любую облачность', 'SAR передает цветное фото 8K', 'SAR измеряет химический состав', 1, 'Радары Sentinel-1 (SAR) проникают сквозь облака и работают круглые сутки. Нефтяная пленка гасит морскую рябь, создавая гладкую поверхность, отражающую сигнал в сторону.'),
        ('Что означает термин Dark Ship (Теневое судно) в системах мониторинга?', 'Судно в черной окраске', 'Судно, отключившее транспондер AIS', 'Судно со сломанными огнями', 'Подводная лодка', 1, 'Dark Ship — это танкер, который намеренно отключает приемопередатчик AIS для скрытия незаконной перевалки нефти или захода в заповедник.'),
        ('Сколько нефти ежегодно попадает в акваторию Каспийского моря по оценкам экологов?', 'До 5,000 тонн', 'До 25,000 тонн', 'До 120,000 тонн', 'Нефть не попадает', 2, 'По данным экологических исследований, в Каспийское море ежегодно попадает до 120,000 тонн нефти из-за утечек, промышленных стоков и теневых сбросов.')
        """)

    conn.commit()
    conn.close()

def get_all_reports():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM reports ORDER BY id DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def insert_report(title, category, latitude, longitude, description, author, status="Принято в обработку", status_color="info", image_url="https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=600&auto=format&fit=crop&q=60"):
    conn = get_db_connection()
    cursor = conn.cursor()
    ts = time.strftime("%Y-%m-%d %H:%M")
    cursor.execute("""
    INSERT INTO reports (title, category, latitude, longitude, description, author, timestamp, status, status_color, image_url)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (title, category, latitude, longitude, description, author, ts, status, status_color, image_url))
    conn.commit()
    report_id = cursor.lastrowid
    conn.close()
    return report_id

def log_telemetry_event(mmsi, vessel_name, lat, lon, speed, course, ais_online, dark_ship, geofence):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO telemetry_logs (mmsi, vessel_name, latitude, longitude, speed_knots, course, ais_online, dark_ship_detected, geofence_violation, timestamp)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (mmsi, vessel_name, lat, lon, speed, course, 1 if ais_online else 0, 1 if dark_ship else 0, 1 if geofence else 0, int(time.time())))
    conn.commit()
    conn.close()

def save_sar_ml_detection(sample_id, location_name, spill_area, volume, threat, confidence, coords):
    conn = get_db_connection()
    cursor = conn.cursor()
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
    INSERT INTO sar_ml_detections (sample_id, location_name, spill_area_sqkm, volume_tons, threat_level, confidence_percent, coordinates, timestamp)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (sample_id, location_name, spill_area, volume, threat, confidence, coords, ts))
    conn.commit()
    conn.close()

def get_quiz_questions():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM quiz_bank")
    rows = cursor.fetchall()
    conn.close()
    
    questions = []
    for r in rows:
        questions.append({
            "id": r["id"],
            "question": r["question"],
            "options": [r["option_0"], r["option_1"], r["option_2"], r["option_3"]],
            "correct": r["correct_idx"],
            "explanation": r["explanation"]
        })
    return questions

if __name__ == "__main__":
    init_db()
    print("✅ SQLite database initialized successfully at caspian.db")
