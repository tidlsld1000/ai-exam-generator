# AI Exam Generator V1.1.2

AI-powered CSAT question generation and multi-stage quality validation.

## Supported Subjects

- Korean
- Mathematics
- English

## Key Features

- On-demand question generation
- Five-choice multiple-choice questions
- Gemini AI generation and independent answer review
- Python rule-based quality validation
- Mathematical premise contradiction detection
- SymPy-based rational limit verification
- Individual option validation
- Incorrect answer and multiple-answer detection
- Selective question regeneration
- Manual approval workflow
- Exam practice and learning statistics

## AI Models

- Primary: Gemini 3.5 Flash Lite
- Fallback: Gemini 3.8 Flash

## Technology Stack

- Python
- Streamlit
- Google Gemini API
- SymPy
- Pydantic
- FAISS

## Validation

The final live mathematics test passed 10/10 checks.

- API calls: 2
- Execution time: 4.72 seconds
- Unresolved questions: 0

These results describe one final test case, not overall accuracy.

## Live Demo

https://ai-exam-generator-itj.streamlit.app

## Run Locally

Install dependencies:

    pip install -r requirements.txt

Configure GEMINI_API_KEY securely, then run:

    streamlit run app_v3.py

## Limitations

Generated questions are not official CSAT questions.
Symbolic verification supports selected rational limit problems.
Unsupported mathematical expressions use the existing review pipeline.
AI-generated questions may contain errors and require manual approval.

## Author

In Taejun