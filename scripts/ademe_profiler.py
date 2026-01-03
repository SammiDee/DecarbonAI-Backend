import argparse
import sys
from pathlib import Path
from typing import List, Optional

import pandas as pd
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()

def load_data(file_path: Path) -> pd.DataFrame:
    """Loads the CSV file into a pandas DataFrame."""
    if not file_path.exists():
        console.print(f"[bold red]❌ Error: File not found at {file_path}[/bold red]")
        sys.exit(1)
    
    try:
        # Load with low_memory=False to avoid dtypes warnings on large mixed files
        df = pd.read_csv(file_path, low_memory=False)
        console.print(f"[green]✅ Loaded data from {file_path} ({len(df)} rows, {len(df.columns)} columns)[/green]")
        return df
    except Exception as e:
        console.print(f"[bold red]❌ Error reading CSV: {e}[/bold red]")
        sys.exit(1)

def display_transposed_row(row: pd.Series, title: str):
    """Displays a single row transposed (Column | Value) in a table."""
    table = Table(title=title, show_header=True, header_style="bold magenta")
    table.add_column("Column Name", style="cyan", no_wrap=False)
    table.add_column("Value", style="yellow")

    for col_name, value in row.items():
        table.add_row(str(col_name), str(value))

    console.print(table)

def list_all_columns(df: pd.DataFrame):
    """Lists all column names sorted alphabetically."""
    cols = sorted(df.columns.tolist())
    
    table = Table(title="All Available Columns", show_header=False, box=None)
    table.add_column("Name", style="dim")
    
    # split into columns for compact view if needed, but simple list is fine for "all names" requested
    # user asked for "juste les noms"
    for col in cols:
        table.add_row(col)
        
    console.print(Panel(table, title="Metadata: Column List", border_style="blue"))


def explore_content(df: pd.DataFrame, keyword: str):
    """Searches for a row with keyword or falls back to a good default row."""
    console.rule("[bold blue]Content Exploration[/bold blue]")
    
    # 1. Search Logic
    found = False
    target_row = None
    search_msg = ""

    # Simple text search across string columns (expensive but effective for exploration)
    # We prioritize 'Nom base français' if it exists for speed, otherwise full scan
    search_col = 'Nom base français'
    if search_col in df.columns:
        mask = df[search_col].astype(str).str.contains(keyword, case=False, na=False)
        matches = df[mask]
        if not matches.empty:
            target_row = matches.iloc[0]
            search_msg = f"Found row matching keyword '{keyword}' in '{search_col}'"
            found = True
    
    # If not found in specific column, or column missing, try broad search (optional, but requested logic is "Chercher une ligne")
    if not found:
        # Fallback to "Smart Default"
        console.print(f"[yellow]Keyword '{keyword}' not found (or column missing). Switching to Fallback Mode.[/yellow]")
        
        # Criteria: columns 'Nom base français' and 'Nom attribut français' should be non-null
        required_cols = [c for c in ['Nom base français', 'Nom attribut français'] if c in df.columns]
        
        if required_cols:
            full_rows = df.dropna(subset=required_cols)
            if not full_rows.empty:
                target_row = full_rows.iloc[0]
                search_msg = f"Fallback: First row with valid {required_cols}"
            else:
                target_row = df.iloc[0]
                search_msg = "Fallback: First row of dataset (no better candidate found)"
        else:
            target_row = df.iloc[0]
            search_msg = "Fallback: First row of dataset"

    # 2. Display Result
    display_transposed_row(target_row, title=search_msg)

    # 3. List Columns
    list_all_columns(df)

def main():
    parser = argparse.ArgumentParser(description="Explore ADEME Carbon Database Content")
    parser.add_argument("file_path", nargs="?", default="data/base_carbone.csv", type=Path, help="Path to the CSV file")
    parser.add_argument("--keyword", "-k", type=str, default="Salades", help="Keyword to search for in the name")
    args = parser.parse_args()

    df = load_data(args.file_path)
    explore_content(df, keyword=args.keyword)

if __name__ == "__main__":
    main()
