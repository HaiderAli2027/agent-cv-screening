# 🤖 AI CV Screening Agent

Automatically extract, analyze, and match CVs to job descriptions using AI-powered agents with Groq integration. Fast, scalable, and built to simplify modern recruitment workflows.

---

## 📋 Overview

Manual CV screening is slow, repetitive, and difficult to scale. This AI-driven system automates the hiring workflow by intelligently processing resumes and ranking candidates against job requirements.
- **📄 Extracting** applicant data from PDF, DOCX, and scanned documents
- **🤖 Parsing** structured information using AI agents
- **🎯 Matching** applicants to jobs with intelligent scoring
- **📚 Learning** from your feedback to improve future matches

The system works in **3 simple stages**:

1. **CV Parser Agent** → Extracts skills, experience, education
2. **Job Matcher Agent** → Calculates match scores (0-100%)
3. **Human Feedback Loop** → Improves future matching

Think of it as your personal AI recruiter that gets smarter every time you use it!

---

## ✨ Features

- ✅ **Multi-Format Support** - PDF, DOCX, and scanned documents
- ✅ **AI-Powered Parsing** - Understands complex CV formats
- ✅ **Smart Matching** - Skills, experience, education alignment
- ✅ **Lightning Fast** - 10x faster with Groq API
- ✅ **Beautiful UI** - Clean terminal interface with colors
- ✅ **Learns & Improves** - Gets smarter from your feedback
- ✅ **Easy Commands** - Simple CLI, no complexity
- ✅ **Customizable** - Adjust models, weights, processing

---

## 🏗️ Architecture

**How it Works:**

```
User CVs & Jobs
      ↓
 CV Parser Agent (AI)
      ↓
Parse: Name, Skills, Experience
      ↓
 Job Matcher Agent (AI)
      ↓
Calculate Match Scores (0-100%)
      ↓
Show Ranked Results
      ↓
Human Reviews & Provides Feedback
      ↓
Knowledge Base Learns → Future Matches Improve
```

**Data Flow:**

1. **Input:** CVs in `data/cvs/` (PDF/DOCX) + Jobs in `data/jobs/` (TXT)
2. **Processing:** Parse CVs → Extract structured data → Match to jobs
3. **Output:** Results in JSON files with match scores
4. **Learning:** Your feedback improves the system

**Project Structure:**

```
agent-cv-screening/
├── orchestrator.py          # Main program
├── pyproject.toml           # Dependencies
├── .env                     # Your API keys
├── src/
│   ├── ai/                  # CV parser & job matcher agents
│   ├── config/              # Settings
│   ├── db/                  # Data storage
│   ├── tools/               # PDF/DOCX/OCR readers
│   └── utils/               # Helper functions
└── data/
    ├── cvs/                 # Your CV files go here
    ├── jobs/                # Your job descriptions go here
    └── *.json               # Results & storage
```

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11 or higher
- API Keys: Groq and OpenAI (free tiers available)

### Installation (5 Steps)

**1. Clone the repository**

```bash
git clone https://github.com/yourusername/agent-cv-screening.git
cd agent-cv-screening
```

**2. Install dependencies**

```bash
pip install -e .
```

**3. Configure API keys**

```bash
# Copy environment template
cp .env.example .env

# Edit .env and add your keys
nano .env
```

**4. Add your data**

```bash
# Place CV files in data/cvs/
# Place job descriptions in data/jobs/
```

**5. Run the system**

```bash
python orchestrator.py full-pipeline
```

### Available Commands

```bash
# Run complete pipeline (recommended)
python orchestrator.py full-pipeline

# Extract CVs only
python orchestrator.py extract-cvs

# Match applicants to jobs
python orchestrator.py match-jobs

# View all job matches
python orchestrator.py view-jobs

# Get top applicants for a job
python orchestrator.py top-applicants civil_engineer 5

# Collect feedback to improve matching
python orchestrator.py collect-feedback
```

### Quick Example

```bash
# 1. Extract CVs from your files
python orchestrator.py extract-cvs

# 2. Match them to your jobs
python orchestrator.py match-jobs

# 3. See the top 3 candidates for "civil_engineer" job
python orchestrator.py top-applicants civil_engineer 3

# 4. Review and provide feedback
python orchestrator.py collect-feedback
```

### Configuration

Create `.env` file with:

```env
GROQ_API_KEY=your_groq_key
OPENAI_API_KEY=your_openai_key
LLM_MODEL=groq/llama-3.1-70b-versatile
FALLBACK_MODEL=gpt-4o
`
```
