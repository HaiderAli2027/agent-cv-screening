"""
Orchestrator - Main application entry point.
Controls the two-stage agent pipeline with human feedback loop:
  1. CV Parser Agent: Extracts applicant data from CVs
  2. Job Matcher Agent: Matches applicants to available jobs
  3. Feedback Loop: Collect human feedback on applicant selections

The feedback is stored in knowledge base and influences future selections:
- LLM Score: 90% weight
- Feedback Score: 10% weight

Usage:
  python orchestrator.py full-pipeline    # Run both stages + feedback loop
  python orchestrator.py extract-cvs      # Extract CVs only
  python orchestrator.py match-jobs       # Match jobs only
  python orchestrator.py view-jobs        # View job matches
"""
import logging
import json
from pathlib import Path
from rich.console import Console
from rich.table import Table
import typer

from src.ai.cv_parser import cv_parser_agent
from src.ai.job_matcher import job_matcher_agent
from src.db.knowledge_base import knowledge_base

# Setup
console = Console()
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = typer.Typer(help="AI CV Screening System - Multi-Agent with Human Feedback Loop")


def display_header(title: str) -> None:
    """Display formatted section header"""
    console.print(f"\n[bold cyan]{'=' * 60}[/bold cyan]")
    console.print(f"[bold cyan]{title.center(60)}[/bold cyan]")
    console.print(f"[bold cyan]{'=' * 60}[/bold cyan]\n")


def display_applicants_table(matches: list, job_id: str = "") -> None:
    """
    Display applicants in a clean, readable card format.
    Shows each applicant's details stacked vertically for easy reading.
    """
    if not matches:
        console.print("[yellow]No applicants to display[/yellow]\n")
        return
    
    for idx, match in enumerate(matches, 1):
        rank = match.get("rank", idx)
        name = match.get("name") or "Unknown"
        email = match.get("email") or "N/A"
        match_pct = f"{match.get('match_percentage', 0):.1f}%"
        
        # Get feedback from knowledge base
        feedback = get_applicant_feedback(job_id, name)
        score = feedback.get("score")
        
        # Skills summary
        matched_skills = match.get("matched_skills", [])
        missing_skills = match.get("missing_skills", [])
        
        # Format skills with wrapping for readability
        matched_str = ", ".join(matched_skills) if matched_skills else "None"
        missing_str = ", ".join(missing_skills) if missing_skills else "None"
        
        feedback_score = f"{score}/100" if score is not None else "N/A"
        
        # Color-code match percentage
        if match.get('match_percentage', 0) >= 80:
            match_color = "green"
        elif match.get('match_percentage', 0) >= 60:
            match_color = "yellow"
        else:
            match_color = "orange1"
        
        # Color-code feedback score
        if score is not None:
            if score >= 80:
                feedback_color = "green"
            elif score >= 60:
                feedback_color = "yellow"
            else:
                feedback_color = "orange1"
        else:
            feedback_color = "cyan"
        
        # Display applicant card
        console.print(f"\n[bold cyan]{'─' * 80}[/bold cyan]")
        console.print(f"[bold yellow]  CANDIDATE #{rank}[/bold yellow]")
        console.print(f"[bold cyan]{'─' * 80}[/bold cyan]")
        console.print(f"  [bold]Name:[/bold] {name}")
        console.print(f"  [bold]Email:[/bold] {email}")
        console.print(f"  [bold]Match Score:[/bold] [{match_color}]{match_pct}[/{match_color}]")
        
        if score is not None:
            console.print(f"  [bold]Your Feedback:[/bold] [{feedback_color}]{feedback_score}[/{feedback_color}]")
        
        console.print(f"\n  [bold][green]✓ Matched Skills:[/green][/bold]")
        console.print(f"    {matched_str}")
        
        console.print(f"\n  [bold][red]✗ Missing Skills:[/red][/bold]")
        console.print(f"    {missing_str}")
    
    console.print(f"\n[bold cyan]{'─' * 80}[/bold cyan]\n")


def collect_feedback(job_id: str, matches: list) -> None:
    """
    Collect human feedback on applicant selections.
    
    Feedback weights: 10% of final selection score
    User can provide feedback on any/all candidates
    """
    if not matches:
        return
    
    display_header("📝 FEEDBACK COLLECTION")
    console.print("[cyan]Provide feedback on applicants (optional)[/cyan]")
    console.print("[cyan]Rate applicants: 0-100 (0=reject, 100=perfect)[/cyan]")
    console.print("[cyan]Type 'skip' to finish feedback[/cyan]\n")
    
    feedback_given = False
    
    while True:
        console.print("[yellow]Enter applicant number (1-{}) or 'skip':".format(len(matches)), end=" ")
        choice = input().strip().lower()
        
        if choice == "skip" or choice == "":
            break
        
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(matches):
                applicant = matches[idx]
                console.print(f"\n[bold]Feedback for: {applicant['name']}[/bold]")
                console.print("Enter score (0-100):", end=" ")
                
                score_input = input().strip()
                try:
                    score = int(score_input)
                    
                    console.print("Enter comment (optional):", end=" ")
                    comment = input().strip()
                    
                    # Save feedback to knowledge base
                    knowledge_base.save_feedback(
                        job_id=job_id,
                        applicant_name=applicant['name'],
                        feedback_score=score,
                        comment=comment
                    )
                    
                    console.print(f"[green]✓ Feedback saved: {applicant['name']} = {score}[/green]\n")
                    feedback_given = True
                    
                except ValueError:
                    console.print("[red]Invalid score. Please enter a number 0-100[/red]\n")
            else:
                console.print("[red]Invalid selection[/red]\n")
        except ValueError:
            console.print("[red]Invalid input[/red]\n")
    
    if feedback_given:
        console.print("[green]✓ Feedback saved to knowledge base[/green]\n")
    else:
        console.print("[cyan]No feedback provided[/cyan]\n")


def get_applicant_feedback(job_id: str, applicant_name: str) -> dict:
    """Retrieve feedback score and comment for an applicant"""
    kb_data = knowledge_base._load_data()
    for feedback_entry in kb_data.get("feedback", []):
        if (feedback_entry.get("job_id") == job_id and 
            feedback_entry.get("applicant_name") == applicant_name):
            return {
                "score": feedback_entry.get("score"),
                "comment": feedback_entry.get("comment", "")
            }
    return {"score": None, "comment": ""}


def display_job_matches(job_matches: dict, limit: int = 15) -> None:
    """Display job-to-applicant matches from results with detailed info"""
    if not job_matches:
        console.print("[yellow]No matches found[/yellow]\n")
        return
    
    for job_id, matches in job_matches.items():
        if matches:
            console.print(f"\n[bold green]JOB: {job_id.upper().replace('_', ' ')}[/bold green]")
            console.print(f"[cyan]Found {len(matches)} matched applicants[/cyan]")
            console.print("[cyan]" + "=" * 140 + "[/cyan]\n")
            
            # Show top N matches with detailed information
            for idx, match in enumerate(matches[:limit], 1):
                rank = match.get("rank", idx)
                name = match.get("name") or "Unknown"
                email = match.get("email") or "N/A"
                match_pct = f"{match.get('match_percentage', 0):.1f}%"
                
                # Get feedback from knowledge base
                feedback = get_applicant_feedback(job_id, name)
                score = feedback.get("score")
                comment = feedback.get("comment", "")
                
                # Format the match percentage with color
                if match.get('match_percentage', 0) >= 80:
                    match_pct_display = f"[green]{match_pct}[/green]"
                elif match.get('match_percentage', 0) >= 60:
                    match_pct_display = f"[yellow]{match_pct}[/yellow]"
                else:
                    match_pct_display = f"[orange1]{match_pct}[/orange1]"
                
                # Display header for each applicant
                console.print(f"[bold cyan]CANDIDATE #{rank}[/bold cyan]")
                console.print(f"   [bold]Name:[/bold] {name}")
                console.print(f"   [bold]Email:[/bold] {email}")
                console.print(f"   [bold]Match Score:[/bold] {match_pct_display}")
                
                # Display feedback if available
                if score is not None:
                    if score >= 80:
                        score_display = f"[green]{score}/100[/green]"
                    elif score >= 60:
                        score_display = f"[yellow]{score}/100[/yellow]"
                    else:
                        score_display = f"[orange1]{score}/100[/orange1]"
                    console.print(f"   [bold]Agent Feedback Score:[/bold] {score_display}")
                    if comment:
                        console.print(f"   [bold]Comment:[/bold] {comment}")
                
                # Display skills summary
                matched_skills = match.get("matched_skills", [])
                missing_skills = match.get("missing_skills", [])
                
                if matched_skills:
                    skills_str = ", ".join(matched_skills[:5])
                    if len(matched_skills) > 5:
                        skills_str += f", +{len(matched_skills) - 5} more"
                    console.print(f"   [green][+] Matched Skills:[/green] {skills_str}")
                
                if missing_skills:
                    missing_str = ", ".join(missing_skills[:3])
                    if len(missing_skills) > 3:
                        missing_str += f", +{len(missing_skills) - 3} more"
                    console.print(f"   [red][-] Missing Skills:[/red] {missing_str}")
                
                console.print("[cyan]" + "-" * 140 + "[/cyan]")
            
            if len(matches) > limit:
                console.print(f"[cyan]... and {len(matches) - limit} more applicants[/cyan]")
            console.print()


@app.command()
def full_pipeline():
    """Execute complete pipeline: Extract CVs → Match to Jobs"""
    
    display_header("AI CV SCREENING SYSTEM - FULL PIPELINE")
    
    # ========== STAGE 1: CV EXTRACTION ==========
    display_header("STAGE 1: CV EXTRACTION")
    
    console.print("[bold cyan]Invoking CV Parser Agent...[/bold cyan]\n")
    cv_result = cv_parser_agent.process_all_cvs()
    
    if not cv_result.get("success"):
        console.print(f"[red]❌ CV extraction failed: {cv_result.get('error')}[/red]")
        return
    
    console.print("[green]✅ Stage 1 Complete[/green]")
    console.print(f"   • CVs processed: {cv_result.get('total_cvs', 0)}")
    console.print(f"   • New applicants: {cv_result.get('new_applicants', 0)}")
    console.print(f"   • Total in system: {cv_result.get('total_in_system', 0)}\n")
    
    # ========== STAGE 2: JOB MATCHING ==========
    display_header("STAGE 2: JOB MATCHING")
    
    console.print("[bold cyan]Invoking Job Matcher Agent...[/bold cyan]\n")
    match_result = job_matcher_agent.match_applicants_to_jobs()
    
    if not match_result.get("success"):
        console.print(f"[red]❌ Job matching failed: {match_result.get('error')}[/red]")
        return
    
    console.print("[green]✅ Stage 2 Complete[/green]")
    console.print(f"   • Jobs processed: {match_result.get('total_jobs', 0)}")
    console.print(f"   • Unique applicants: {match_result.get('total_applicants', 0)}")
    console.print(f"   • Matches generated: {match_result.get('unique_matches', 0)}\n")
    
    # Display results
    display_job_matches(job_matcher_agent.job_matches, limit=10)
    
    # ========== STAGE 3: FEEDBACK COLLECTION ==========
    display_header("STAGE 3: HUMAN FEEDBACK COLLECTION")
    
    console.print("[cyan]Knowledge Base: Feedback is optional but helps improve future selections[/cyan]")
    console.print("[cyan]Feedback Weight: 10% | LLM Score Weight: 90%\n[/cyan]")
    
    # Collect feedback for each job
    for job_id, matches in job_matcher_agent.job_matches.items():
        if matches:
            console.print(f"[bold yellow]Job: {job_id.upper().replace('_', ' ')}[/bold yellow]")
            collect_feedback(job_id, matches)
    
    # ========== SUMMARY ==========
    display_header("EXECUTION SUMMARY")
    
    console.print("[bold cyan]📁 Output Files:[/bold cyan]")
    console.print("   ✓ data/applicants.json - Extracted applicant profiles")
    console.print("   ✓ data/cv_registry.json - Processing registry")
    console.print("   ✓ data/job_applicant_mappings.json - Job-applicant matches")
    console.print("   ✓ data/knowledge_base.json - Human feedback database\n")
    
    console.print("[bold cyan]📊 Statistics:[/bold cyan]")
    console.print(f"   • Total applicants: {match_result.get('total_applicants', 0)}")
    console.print(f"   • Total jobs: {match_result.get('total_jobs', 0)}")
    console.print(f"   • Unique matches: {match_result.get('unique_matches', 0)}\n")
    
    # Display knowledge base summary
    display_header("KNOWLEDGE BASE STATUS")
    
    for job_id in job_matcher_agent.job_matches.keys():
        summary = knowledge_base.get_job_feedback_summary(job_id)
        if summary.get("total_feedback", 0) > 0:
            console.print(f"[bold cyan]{job_id.upper().replace('_', ' ')}[/bold cyan]")
            console.print(f"   • Feedback entries: {summary.get('total_feedback', 0)}")
            console.print(f"   • Unique applicants rated: {summary.get('applicants', 0)}")
            console.print(f"   • Average feedback score: {summary.get('average_score', 0):.1f}%\n")


@app.command()
def extract_cvs():
    """Run Stage 1 only: Extract and parse CVs"""
    
    display_header("STAGE 1: CV EXTRACTION ONLY")
    
    console.print("[bold cyan]Processing CVs...[/bold cyan]\n")
    result = cv_parser_agent.process_all_cvs()
    
    if not result.get("success"):
        console.print(f"[red]❌ Failed: {result.get('error')}[/red]")
        return
    
    console.print("[green]✅ Extraction Complete[/green]")
    console.print(f"   • CVs: {result.get('total_cvs', 0)}")
    console.print(f"   • New: {result.get('new_applicants', 0)}")
    console.print(f"   • Total: {result.get('total_in_system', 0)}\n")
    console.print("[cyan]Output: data/applicants.json[/cyan]\n")


@app.command()
def match_jobs():
    """Run Stage 2 only: Match applicants to jobs"""
    
    display_header("STAGE 2: JOB MATCHING ONLY")
    
    applicants_file = Path("data/applicants.json")
    if not applicants_file.exists():
        console.print("[red]❌ No applicants found. Run 'orchestrator.py extract-cvs' first[/red]\n")
        return
    
    console.print("[bold cyan]Matching applicants to jobs...[/bold cyan]\n")
    result = job_matcher_agent.match_applicants_to_jobs()
    
    if not result.get("success"):
        console.print(f"[red]❌ Failed: {result.get('error')}[/red]")
        return
    
    console.print("[green]✅ Matching Complete[/green]")
    console.print(f"   • Jobs: {result.get('total_jobs', 0)}")
    console.print(f"   • Unique applicants: {result.get('total_applicants', 0)}")
    console.print(f"   • Matches: {result.get('unique_matches', 0)}\n")
    console.print("[cyan]Output: data/job_applicant_mappings.json[/cyan]\n")
    
    display_job_matches(job_matcher_agent.job_matches, limit=10)


@app.command()
def view_jobs(job_name: str = typer.Option(None, "--job", help="Filter by job name"),
              top_n: int = typer.Option(None, "--top", help="Show only top N applicants (e.g., --top 2)")):
    """View job-applicant matches from results"""
    
    display_header("JOB-APPLICANT MATCHES")
    
    matches_file = Path("data/job_applicant_mappings.json")
    if not matches_file.exists():
        console.print("[red]❌ No matches file found. Run full pipeline first.[/red]\n")
        return
    
    import json
    with open(matches_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    job_matches = data.get("job_applicant_mappings", {})
    
    if job_name:
        job_key = job_name.lower().replace(" ", "_")
        if job_key in job_matches:
            matches = job_matches[job_key]
            
            # Apply top_n filter if specified
            if top_n and top_n > 0:
                matches = matches[:top_n]
                console.print(f"[bold cyan]Showing top {top_n} applicants[/bold cyan]\n")
            
            # Display in table format
            console.print(f"\n[bold green]JOB: {job_key.upper().replace('_', ' ')}[/bold green]")
            console.print(f"[cyan]Total applicants: {len(job_matches[job_key])}[/cyan]\n")
            display_applicants_table(matches, job_id=job_key)
        else:
            console.print(f"[yellow]Job '{job_name}' not found[/yellow]\n")
            console.print("[cyan]Available jobs:[/cyan]")
            for j in job_matches.keys():
                console.print(f"   • {j}")
            console.print()
    else:
        # Interactive mode: ask user to select job and top_n
        if not job_matches:
            console.print("[yellow]No jobs available[/yellow]\n")
            return
        
        console.print("[cyan]Available jobs:[/cyan]")
        job_list = list(job_matches.keys())
        for idx, job in enumerate(job_list, 1):
            total = len(job_matches[job])
            console.print(f"   {idx}. {job.upper().replace('_', ' ')} ({total} applicants)")
        
        console.print("\n[cyan]Select job (enter number) or 'exit':[/cyan] ", end="")
        job_choice = input().strip().lower()
        
        if job_choice == "exit" or job_choice == "":
            return
        
        try:
            job_idx = int(job_choice) - 1
            if 0 <= job_idx < len(job_list):
                selected_job = job_list[job_idx]
                matches = job_matches[selected_job]
                
                # Ask for top_n if not provided
                console.print(f"\n[cyan]How many top applicants do you want to see? (max: {len(matches)})[/cyan] ", end="")
                limit_input = input().strip()
                
                try:
                    limit = int(limit_input)
                    if limit > 0 and limit <= len(matches):
                        matches = matches[:limit]
                        console.print(f"[bold cyan]Showing top {limit} applicants[/bold cyan]\n")
                    else:
                        console.print(f"[yellow]Invalid input. Showing all {len(matches)} applicants[/yellow]\n")
                except ValueError:
                    console.print(f"[yellow]Invalid input. Showing all {len(matches)} applicants[/yellow]\n")
                
                # Display in table format
                console.print(f"\n[bold green]JOB: {selected_job.upper().replace('_', ' ')}[/bold green]")
                console.print(f"[cyan]Total applicants: {len(job_matches[selected_job])}[/cyan]\n")
                display_applicants_table(matches, job_id=selected_job)
            else:
                console.print("[red]Invalid selection[/red]\n")
        except ValueError:
            console.print("[red]Invalid input[/red]\n")


@app.command()
def top_applicants(job_name: str = typer.Argument(..., help="Job name (e.g., civil_engineer)"),
                   count: int = typer.Argument(2, help="Number of top applicants to show (default: 2)")):
    """Show top N most relevant applicants for a specific job"""
    
    display_header("TOP APPLICANTS FINDER")
    
    matches_file = Path("data/job_applicant_mappings.json")
    if not matches_file.exists():
        console.print("[red]❌ No matches file found. Run full pipeline first.[/red]\n")
        return
    
    if count < 1:
        console.print("[red]❌ Count must be at least 1[/red]\n")
        return
    
    import json
    with open(matches_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    job_matches = data.get("job_applicant_mappings", {})
    job_key = job_name.lower().replace(" ", "_")
    
    if job_key not in job_matches:
        console.print(f"[red]❌ Job '{job_name}' not found[/red]\n")
        console.print("[cyan]Available jobs:[/cyan]")
        for j in job_matches.keys():
            console.print(f"   • {j}")
        console.print()
        return
    
    matches = job_matches[job_key][:count]
    
    if not matches:
        console.print(f"[yellow]No applicants found for job '{job_name}'[/yellow]\n")
        return
    
    console.print(f"[bold green]JOB: {job_key.upper().replace('_', ' ')}[/bold green]")
    console.print(f"[cyan]Showing top {len(matches)} most relevant applicants (out of {len(job_matches[job_key])} total)[/cyan]\n")
    
    display_applicants_table(matches, job_id=job_key)


if __name__ == "__main__":
    app()
