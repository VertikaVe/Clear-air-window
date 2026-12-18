# 🌍 Clear Air Window

**A Smart Air Quality Assistant that helps you find comparatively better times to step outside.**

[![Live Demo](https://img.shields.io/badge/Live-Demo-brightgreen)](https://airwise-jet.vercel.app)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Backend-Flask-lightgrey)](https://flask.palletsprojects.com/)
[![AWS](https://img.shields.io/badge/Cloud-AWS-orange)](https://aws.amazon.com/)

🔗 **Live Demo:** https://airwise-jet.vercel.app

## 📌 Overview

Clear Air Window is an air-quality assistant designed to help people make more informed decisions about outdoor activities.

It combines air-quality forecasts, weather information, historical pollution trends, and nearby monitoring-station measurements to identify comparatively better outdoor activity windows.

The application supports multiple AQI systems and provides transparent information about data sources, freshness, and forecast limitations.

## 📸 Application Preview

![Clear Air Window Dashboard](docs/screenshots/dashboard.png)

## ✨ Features

- **Live City Search:** Search for cities and locations.
- **Multiple AQI Systems:** US AQI, European AQI, and calculated India NAQI.
- **Air Quality Forecast:** View PM2.5, PM10, and forecast AQI.
- **Weather Information:** Temperature, humidity, wind speed, and precipitation.
- **Monitoring Stations:** Access nearby measured pollutant readings through OpenAQ.
- **Outdoor Activity Recommendations:** Compare better available time windows for walking, running, cycling, and children's play.
- **Historical Trends:** Explore daily pollution patterns and historical averages.
- **48-Hour Forecast:** View upcoming air-quality and temperature trends.
- **Saved Places:** Save locations and compare air-quality conditions.
- **Data Freshness:** View timestamps and distinguish model estimates from actual station measurements.

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Backend | Flask |
| Frontend | HTML, CSS, JavaScript |
| Data Visualization | Chart.js |
| Air Quality Forecast | Open-Meteo / CAMS |
| Weather Data | Open-Meteo |
| Station Measurements | OpenAQ v3 |
| Local Database | SQLite |
| Cloud Architecture | AWS Lambda, DynamoDB |
| Deployment | Vercel |
| Version Control | Git and GitHub |

## 🔌 Data Sources

| Data | Provider | API Key |
|---|---|---|
| Air-quality forecast | Open-Meteo / CAMS | Not required |
| Weather forecast | Open-Meteo | Not required |
| Location search | Open-Meteo | Not required |
| Actual station measurements | OpenAQ v3 | Required |

**Important:** Modelled air-quality forecasts and actual monitoring-station measurements are different data types. The application identifies them separately.

## 🏗️ Architecture
![Clear Air Window Architecture](docs/screenshots/architecture.png)
The application follows a modular architecture:

1. The frontend collects location and activity preferences.
2. Flask API endpoints process requests.
3. Backend services retrieve air-quality, weather, and station data.
4. Data is processed and returned to the frontend.
5. The frontend displays forecasts, historical trends, and recommended time windows.

An AWS Lambda collector and DynamoDB storage integration are included in the project architecture.

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- Git
- OpenAQ API key for station measurements

### Installation (Windows PowerShell)

```powershell
git clone https://github.com/VertikaVe/Clear-air-window.git

cd Clear-air-window

python -m venv .venv

.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt

Copy-Item .env.example .env
```

Add your OpenAQ API key to `.env`:

```env
OPENAQ_API_KEY=your_api_key_here
```

Run the application:

```powershell
python run.py
```

Open:

```text
http://127.0.0.1:5000
```

### Verify Live APIs

```powershell
python scripts/verify_live.py
```

This script checks supported external API integrations and saves verification evidence.

### Run Tests

```powershell
python -m pip install -r requirements-dev.txt

python -m pytest -q
```

## 📁 Project Structure

```text
Clear-air-window/
│
├── api/
├── backend/
│   └── clearair/
│       ├── api/
│       ├── services/
│       ├── domain/
│       ├── storage/
│       └── utils/
│
├── frontend/
│   ├── templates/
│   └── static/
│       ├── css/
│       ├── js/
│       └── vendor/
│
├── aws/
├── scripts/
├── tests/
├── docs/
├── requirements.txt
├── requirements-dev.txt
├── run.py
└── README.md
```

## ☁️ Deployment

The application is deployed on Vercel.

**Live application:** https://airwise-jet.vercel.app

The project also includes AWS infrastructure components for a Lambda-based data collector and DynamoDB storage.

## 🔐 Security

- API credentials are stored through environment variables.
- Secret keys should never be committed to GitHub.
- `.env` is excluded from version control.
- External API failures should be handled without crashing the application.

## ⚠️ Limitations

- Air-quality forecasts are model estimates, not direct sensor measurements.
- Forecast accuracy can vary by location and time.
- Local pollution sources may not be represented accurately.
- Station measurements depend on monitoring-station availability.
- Comparatively better outdoor windows do not guarantee safe air quality.

## 📚 Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API Documentation](docs/API.md)
- [Database](docs/DATABASE.md)
- [Testing](docs/TESTING.md)
- [AWS Deployment](docs/AWS.md)
- [Limitations](docs/LIMITATIONS.md)

## 🙌 Acknowledgements

- Open-Meteo
- Copernicus Atmosphere Monitoring Service (CAMS)
- OpenAQ and its data providers
- AWS

Built for **WeMakeDevs Winter Hacks**.

**AI coding assistance:** Claude (Anthropic).

---

*Clear Air Window — Better-informed decisions for cleaner outdoor experiences.*
