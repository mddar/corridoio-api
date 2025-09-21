#!/usr/bin/env python3
"""
Corridor Thoughts API Service

A FastAPI service that accepts corridor thoughts and commits them to GitHub.
"""

import os
import re
from datetime import datetime
from typing import Optional
import base64
import requests
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security.api_key import APIKeyHeader
from pydantic import BaseModel


# Configuration
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")  # format: "username/repository-name"
API_KEY = os.getenv("API_KEY")  # Your secret API key for authentication

if not all([GITHUB_TOKEN, GITHUB_REPO, API_KEY]):
    raise ValueError("Missing required environment variables: GITHUB_TOKEN, GITHUB_REPO, API_KEY")

# FastAPI setup
app = FastAPI(
    title="Corridor Thoughts API",
    description="API for capturing and publishing corridor thoughts",
    version="1.0.0"
)

# API Key authentication
api_key_header = APIKeyHeader(name="X-API-Key")

def verify_api_key(api_key: str = Depends(api_key_header)):
    if api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )
    return api_key

# Request models
class CorridorThought(BaseModel):
    text: str
    tags: Optional[list[str]] = None

class HealthCheck(BaseModel):
    status: str
    timestamp: str

# Utility functions
def sanitize_filename(text: str) -> str:
    """Create a safe filename from thought text."""
    # Take first 50 chars, remove special characters, replace spaces with hyphens
    safe_text = re.sub(r'[^\w\s-]', '', text[:50]).strip()
    safe_text = re.sub(r'[-\s]+', '-', safe_text).lower()
    return safe_text

def generate_markdown_content(text: str, tags: Optional[list[str]] = None) -> str:
    """Generate Hugo-compatible markdown with frontmatter."""
    now = datetime.now()
    iso_date = now.isoformat()
    
    # Default tags
    thought_tags = ["corridorThought"]
    if tags:
        thought_tags.extend(tags)
    
    # Create title from first few words
    words = text.split()[:8]
    title = " ".join(words)
    if len(text.split()) > 8:
        title += "..."
    
    markdown = f"""---
title: "{title}"
date: {iso_date}
draft: false
tags: {thought_tags}
categories: ["microblog"]
---

{text}
"""
    return markdown

def commit_to_github(filename: str, content: str, commit_message: str) -> dict:
    """Commit a new file to GitHub repository."""
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/content/thoughts/{filename}"
    
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    
    # Encode content to base64
    encoded_content = base64.b64encode(content.encode()).decode()
    
    data = {
        "message": commit_message,
        "content": encoded_content,
        "branch": "main"  # or your default branch
    }
    
    response = requests.put(url, headers=headers, json=data)
    
    if response.status_code == 201:
        return response.json()
    else:
        raise HTTPException(
            status_code=response.status_code,
            detail=f"GitHub API error: {response.text}"
        )

# API Routes
@app.get("/health", response_model=HealthCheck)
async def health_check():
    """Health check endpoint."""
    return HealthCheck(
        status="healthy",
        timestamp=datetime.now().isoformat()
    )

@app.post("/corridor-thought")
async def create_corridor_thought(
    thought: CorridorThought,
    api_key: str = Depends(verify_api_key)
):
    """Create a new corridor thought and commit to GitHub."""
    
    if not thought.text.strip():
        raise HTTPException(
            status_code=400,
            detail="Thought text cannot be empty"
        )
    
    try:
        # Generate filename with timestamp and sanitized text
        now = datetime.now()
        timestamp = now.strftime("%Y-%m-%d-%H%M%S")
        safe_text = sanitize_filename(thought.text)
        filename = f"{timestamp}-{safe_text}.md"
        
        # Generate markdown content
        markdown_content = generate_markdown_content(thought.text, thought.tags)
        
        # Commit to GitHub
        commit_message = f"Add corridor thought: {thought.text[:50]}{'...' if len(thought.text) > 50 else ''}"
        
        result = commit_to_github(filename, markdown_content, commit_message)
        
        return {
            "success": True,
            "filename": filename,
            "commit_sha": result["commit"]["sha"],
            "html_url": result["content"]["html_url"],
            "message": "Corridor thought successfully added!"
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create corridor thought: {str(e)}"
        )

@app.get("/")
async def root():
    """Root endpoint with basic info."""
    return {
        "message": "Corridor Thoughts API",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "create_thought": "POST /corridor-thought"
        }
    }

@app.get("/debug/config")
async def debug_config():
    """Debug endpoint to check configuration (remove in production!)"""
    return {
        "github_token_set": bool(GITHUB_TOKEN),
        "github_token_length": len(GITHUB_TOKEN) if GITHUB_TOKEN else 0,
        "github_repo": GITHUB_REPO,
        "api_key_set": bool(API_KEY),
    }

if __name__ == "__main__":
    import uvicorn
    import os
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
