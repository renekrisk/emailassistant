from __future__ import annotations

import logging
import time
import json
from typing import List, Dict, Any, Optional
from PyPDF2 import PdfReader

# Imports for different providers
import warnings
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import google.generativeai as genai

try:
    from groq import Groq
except ImportError:
    Groq = None

from .gmail_client import EmailMessage, Attachment
from .calendar_client import CalendarEvent

logger = logging.getLogger("Assistant.Summarize")

def _read_pdf_text(path: str, max_chars: int = 3000) -> str:
    try:
        reader = PdfReader(path)
        chunks = []
        for page in reader.pages:
            text = page.extract_text() or ""
            if text:
                chunks.append(text)
            if sum(len(c) for c in chunks) >= max_chars:
                break
        return "\n".join(chunks)[:max_chars]
    except Exception:
        return ""

def _get_json_summary(provider: str, api_key: str, content: str, calendar_context: str) -> Dict[str, Any]:
    """
    Asks the AI to analyze emails and return a structured JSON object.
    """
    
    # Define the strict schema we expect
    schema_instruction = """
    You must output ONLY valid JSON. No markdown formatting, no code blocks, just the raw JSON string.
    The JSON structure must be:
    {
        "briefing_items": [
            {
                "topic": "Short Topic Title",
                "details": "Concise summary of the situation (max 2 sentences).",
                "action_items": ["Action 1", "Action 2"],
                "related_calendar_event": "Optional: 'Meeting with X tomorrow' if strictly relevant to this email."
            }
        ],
        "suggested_events": [
            {
                "summary": "Meeting with Kris",
                "start_time": "YYYY-MM-DDTHH:MM:SS",
                "end_time": "YYYY-MM-DDTHH:MM:SS",
                "location": "Google Meet",
                "description": "Discussing Q1 goals."
            }
        ],
        "junk_summary": "I filtered X newsletters and Y promotions...",
        "junk_count": 0
    }
    """

    prompt = f"""
    You are Jarvis, a sophisticated AI assistant.
    
    CONTEXT:
    The user's calendar for the next few days:
    {calendar_context}
    
    TASK:
    Analyze the following email batch.
    1. FILTER OUT: Food delivery, Social Media, Security Alerts, and generic Newsletters. Count explicitly in 'junk_count'.
    2. BRIEFING: Identify important work/personal updates for 'briefing_items'.
    3. EVENTS: If an email discusses a CONFIRMED meeting or event that is NOT in the calendar context, extract it into 'suggested_events'. 
       - Use ISO 8601 format for times. 
       - Guess reasonable duration (e.g. 1 hour) if not specified.
    4. OUTPUT: strictly follow the JSON schema below.
    
    {schema_instruction}
    
    EMAIL BATCH:
    {content}
    """

    response_text = ""
    try:
        if provider.lower() == "groq":
            if Groq is None:
                raise ImportError("Groq not installed")
            client = Groq(api_key=api_key)
            completion = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": "You are a JSON-only API. Output strict JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1, # Low temp for valid JSON
                response_format={"type": "json_object"} 
            )
            response_text = completion.choices[0].message.content.strip()
            
        else:
            # Fallback to Gemini
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel('models/gemini-flash-latest')
            # Gemini doesn't have strict JSON mode enforced by API yet, so we pray to the prompt gods
            resp = model.generate_content(prompt)
            response_text = resp.text.strip()
            # Cleanup markdown if present
            if response_text.startswith("```json"):
                response_text = response_text.replace("```json", "").replace("```", "")
        
        return json.loads(response_text)

    except Exception as e:
        logger.error(f"AI JSON Error: {str(e)}")
        # Return an empty safe dict so the pipeline doesn't crash
        return {"briefing_items": [], "junk_summary": "Error processing batch.", "junk_count": 0}


def summarize_emails_structured(emails: List[EmailMessage], events: List[CalendarEvent], provider: str, api_key: str) -> Dict[str, Any]:
    """
    Process emails in chunks and aggregate the JSON results.
    """
    if not emails:
        return {"briefing_items": [], "junk_summary": "No new emails.", "junk_count": 0}

    # 1. Build Calendar Context String
    cal_str = "\n".join([f"- {e.summary} at {e.start}" for e in events[:10]]) # Top 10 events
    
    # 2. Chunking Logic (Keep simplistic char count for TPM safety)
    MAX_CHARS_PER_BATCH = 20000 
    batches = []
    current_batch = []
    current_len = 0
    
    for email in emails:
        # PDF handling checks
        attachment_info = []
        for att in email.attachments:
            if att.mime_type == "application/pdf":
                pdf_text = _read_pdf_text(att.path)
                if pdf_text:
                    attachment_info.append(f"[PDF: {att.filename}] {pdf_text[:800]}")
        
        content = f"ID: {email.message_id} | From: {email.sender} | Subject: {email.subject}\nBody: {email.body or email.snippet}"
        if attachment_info:
            content += "\nAttachments: " + " | ".join(attachment_info)
            
        if current_len + len(content) > MAX_CHARS_PER_BATCH and current_batch:
            batches.append("\n\n---\n\n".join(current_batch))
            current_batch = []
            current_len = 0
        
        current_batch.append(content)
        current_len += len(content)
        
    if current_batch:
        batches.append("\n\n---\n\n".join(current_batch))

    # 3. Aggregate Results
    master_summary = {
        "briefing_items": [],
        "suggested_events": [],
        "junk_count": 0
    }
    
    for i, batch_content in enumerate(batches):
        logger.info(f"Processing batch {i+1}/{len(batches)}...")
        try:
            data = _get_json_summary(provider, api_key, batch_content, cal_str)
            
            # Merge items
            if "briefing_items" in data and isinstance(data["briefing_items"], list):
                master_summary["briefing_items"].extend(data["briefing_items"])

            # Merge events
            if "suggested_events" in data and isinstance(data["suggested_events"], list):
                master_summary["suggested_events"].extend(data["suggested_events"])
            
            # Sum junk
            if "junk_count" in data:
                master_summary["junk_count"] += int(data.get("junk_count", 0))
                
            if i < len(batches) - 1:
                time.sleep(1) # Safety breather
                
        except Exception as e:
            logger.error(f"Batch {i+1} aggregation failed: {e}")
            
    return master_summary
