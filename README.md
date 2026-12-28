# 🎓 EduScholar AI

An AI-powered platform that helps students find scholarships matching their profile.

> **Draft:** Written from the project name, not the code. Confirm each section and fill in the [brackets] before publishing.

## 📑 Contents
Overview · Problem · Objectives · Features · Workflow · Architecture · Tech stack · Setup · Usage · Testing · Limitations · Future scope · Contributing

## 📖 Overview
EduScholar AI collects scholarship information in one place. Students enter their details once and see the schemes they are likely to qualify for, with eligibility rules and deadlines.

## ❗ Problem statement
- Scholarship details are spread across many websites and notices.
- Eligibility rules are long and hard to compare.
- Students often miss deadlines.

## 🎯 Objectives
- Simplify scholarship search.
- Give recommendations based on each student’s profile.
- Make scholarship records easy to maintain.

## ✨ Features
**Students**
- Register and log in
- Create and update a profile
- View recommended scholarships, eligibility and deadlines

**Administrators**
- Add, edit and remove scholarships
- Set eligibility criteria
- View registered students

## ⚙️ Workflow
1. The student registers and enters course, marks, category, family income and state.
2. The system removes schemes whose mandatory rules the student does not meet.
3. The recommendation model ranks the remaining schemes.
4. The student reviews them and applies on the official portal.

## 🏗️ Architecture
```mermaid
flowchart LR
    S[Student] --> UI[Web interface]
    A[Admin] --> UI
    UI --> API[Backend]
    API --> DB[(Database)]
    API --> M[Recommendation engine]
    M --> API
```

## 🛠️ Tech stack
| Layer | Technology |
|---|---|
| Frontend | [technology] |
| Backend | [technology] |
| Database | [technology] |
| AI / ML | [model or API] |

## 🚀 Getting started
**Prerequisites:** Git and [language runtime and version]

```bash
git clone https://github.com/sontirohit999/EDUSCHOLAR-AI.git
cd EDUSCHOLAR-AI
[install command]
[run command]
```

Keep API keys and database passwords in a `.env` file, and add that file to `.gitignore`.

## 💡 Usage
1. Open [local address] in your browser.
2. Create an account and complete your profile.
3. Open the recommendations page.

## 🧪 Testing
| Test case | Expected result |
|---|---|
| Valid login | Dashboard opens |
| Wrong password | Error message appears |
| Income above a scheme’s limit | Scheme is not recommended |
| Admin adds a scheme | Eligible students can see it |

## ⚠️ Limitations
- Results depend on how current the scholarship data is.
- A recommendation does not guarantee eligibility or an award. Check the official notice.

## 🔮 Future scope
- Email or SMS deadline reminders
- Regional language support
- Document verification
- Chatbot for scholarship questions

## 🤝 Contributing
1. Fork the repository.
2. Create a branch: `git checkout -b feature-name`
3. Commit and push your changes.
4. Open a pull request.
