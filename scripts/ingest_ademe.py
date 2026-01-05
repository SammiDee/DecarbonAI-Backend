import argparse
import os
import pickle
import sys
from pathlib import Path
from typing import List, Tuple, Optional

# Add project root to path to allow imports from src
sys.path.append(str(Path(__file__).resolve().parent.parent))

import pandas as pd
from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn
import vertexai
from vertexai.language_models import TextEmbeddingModel

from src.domain.models import EmissionFactor

# Load environment variables
load_dotenv()

console = Console()

# Configuration
DATA_DIR = Path("data")
CSV_PATH = DATA_DIR / "base_carbone.csv"
KB_OUTPUT_PATH = DATA_DIR / "knowledge_base.pkl"
BATCH_SIZE = 10  # Vertex AI embedding batch size

def init_vertex_ai():
    """Initializes Vertex AI SDK."""
    project_id = os.getenv("GCP_PROJECT_ID")
    if not project_id:
        console.print("[bold red]❌ Error: GCP_PROJECT_ID environment variable not set.[/bold red]")
        sys.exit(1)
    
    location = os.getenv("GCP_LOCATION", "us-central1") # Default generic location
    
    try:
        vertexai.init(project=project_id, location=location)
        console.print(f"[green]✅ Vertex AI initialized (Project: {project_id}, Loaction: {location})[/green]")
    except Exception as e:
        console.print(f"[bold red]❌ Failed to initialize Vertex AI: {e}[/bold red]")
        sys.exit(1)

def load_and_map_data(csv_path: Path, limit: Optional[int] = None) -> List[EmissionFactor]:
    """
    Loads CSV and maps rows to EmissionFactor objects.
    Only includes VALID factors (Type Ligne = 'Elément', Statut != 'Archivé').
    """
    if not csv_path.exists():
        console.print(f"[bold red]❌ CSV file not found at {csv_path}[/bold red]")
        sys.exit(1)

    console.print(f"[blue]📂 Loading data from {csv_path}...[/blue]")
    df = pd.read_csv(csv_path, low_memory=False)
    
    console.print(f"[blue]   Total rows in CSV: {len(df):,}[/blue]")
    
    # 1. Filter: Only keep valid emission factors (not archived, type = Elément)
    df = df[df['Type Ligne'] == 'Elément']
    console.print(f"[blue]   After Type Ligne filter: {len(df):,}[/blue]")
    
    df = df[df["Statut de l'élément"] != 'Archivé']
    console.print(f"[blue]   After Archivé filter: {len(df):,}[/blue]")
    
    # 2. Filter: Only keep rows with valid factor values
    df = df[pd.notna(df['Total poste non décomposé'])]
    df = df[df['Total poste non décomposé'] != 0]
    console.print(f"[blue]   After factor value filter: {len(df):,}[/blue]")
    
    # 3. Cleaning & Prep
    df['Nom attribut français'] = df['Nom attribut français'].fillna('')
    df['Tags français'] = df['Tags français'].fillna('')
    df['Incertitude'] = df['Incertitude'].fillna(0.0)
    
    if limit:
        df = df.head(limit)
        console.print(f"[yellow]⚠️  Limiting to {limit} factors for testing.[/yellow]")

    emission_factors = []
    
    for _, row in df.iterrows():
        try:
            # Construct Name
            base_name = str(row.get('Nom base français', ''))
            attr_name = str(row.get('Nom attribut français', ''))
            full_name = f"{base_name} {attr_name}".strip()
            
            # Skip if no name
            if not full_name or full_name == 'nan':
                 continue
            
            ef = EmissionFactor(
                id=str(row.get("Identifiant de l'élément", "")),
                name=full_name,
                unit=str(row.get('Unité français', '')),
                category_path=str(row.get('Code de la catégorie', '')),
                tags=str(row.get('Tags français', '')),
                factor_value=float(row.get('Total poste non décomposé', 0.0)),
                uncertainty=float(row.get('Incertitude', 0.0)),
                source_db="ADEME Base Carbone"
            )
            emission_factors.append(ef)
                
        except Exception as e:
            console.print(f"[red]⚠️  Skipping row {row.get('Identifiant de l\'élément', '?')}: {e}[/red]")
            continue

    console.print(f"[green]✅ Loaded {len(emission_factors):,} valid emission factors.[/green]")
    return emission_factors

def generate_embeddings(factors: List[EmissionFactor]) -> List[Tuple[EmissionFactor, List[float]]]:
    """Generates embeddings for the given factors using Vertex AI."""
    
    try:
        model = TextEmbeddingModel.from_pretrained("text-embedding-004")
    except Exception as e:
        console.print(f"[bold red]❌ Failed to load embedding model: {e}[/bold red]")
        sys.exit(1)

    results = []
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console
    ) as progress:
        
        task = progress.add_task("[cyan]Generating Embeddings...", total=len(factors))
        
        # Process in batches
        for i in range(0, len(factors), BATCH_SIZE):
            batch = factors[i:i+BATCH_SIZE]
            
            # Create text for embedding
            # Format: "{name} | Catégorie: {category_path} | Tags: {tags}"
            texts_to_embed = []
            for ef in batch:
                txt = f"{ef.name} | Catégorie: {ef.category_path} | Tags: {ef.tags or ''}"
                texts_to_embed.append(txt)
            
            try:
                # API Call
                embeddings = model.get_embeddings(texts_to_embed)
                
                # Zip result with original objects
                for ef, emb_obj in zip(batch, embeddings):
                    results.append((ef, emb_obj.values))
                    
            except Exception as e:
                console.print(f"\n[red]❌ Batch processing failed: {e}[/red]")
                # We could choose to continue or stop. Stopping for safety in this POC.
                # Just logging for now to allow partial success if needed
                
            progress.advance(task, advance=len(batch))

    return results

def save_knowledge_base(data: List[Tuple[EmissionFactor, List[float]]], output_path: Path):
    """Serializes the knowledge base to disk."""
    console.print(f"[blue]💾 Saving knowledge base to {output_path}...[/blue]")
    try:
        with open(output_path, 'wb') as f:
            pickle.dump(data, f)
        console.print(f"[bold green]✨ Success! Knowledge base saved ({len(data)} items).[/bold green]")
    except Exception as e:
        console.print(f"[bold red]❌ Error saving pickle: {e}[/bold red]")

def main():
    parser = argparse.ArgumentParser(description="Ingest ADEME CSV into Knowledge Base")
    parser.add_argument("--limit", type=int, default=50, help="Limit number of rows to process (default: 50)")
    parser.add_argument("--full", action="store_true", help="Process the full dataset (overrides --limit)")
    args = parser.parse_args()

    limit = args.limit
    if args.full:
        limit = None
        console.print("[bold yellow]🚀 Full ingestion mode activated![/bold yellow]")

    # 1. Init
    init_vertex_ai()

    # 2. Load
    factors = load_and_map_data(CSV_PATH, limit=limit)
    if not factors:
        console.print("[red]No factors loaded. Exiting.[/red]")
        sys.exit(1)

    # 3. Embed
    kb_data = generate_embeddings(factors)

    # 4. Save
    save_knowledge_base(kb_data, KB_OUTPUT_PATH)

if __name__ == "__main__":
    main()
