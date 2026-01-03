import sys
import pandas as pd
import json
from pathlib import Path
from rich.console import Console

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.agents.ingestion import IngestionAgent

console = Console()

def test_ingestion_live():
    console.print("[bold blue]🧪 Starting Live Ingestion Test (Vertex AI)...[/bold blue]")

    # 1. Create a "dirty" General Ledger DataFrame in memory
    data = {
        "Jrnl": ["ACH", "VEN", "ACH"],
        "Date Ecr.": ["2023-01-15", "2023-01-20", "2023-02-01"],
        "Libellé écriture": ["Facture EDF Siège", "Vente Client X", "Achat Fournitures"],
        "Mnt débit": ["150.50", "0.00", "50.00"],
        "Mnt crédit": ["0.00", "1200.00", "0.00"],
        "Compte": ["606100", "707000", "606400"]
    }
    df = pd.DataFrame(data)
    
    console.print("\n[bold]Input DataFrame Sample:[/bold]")
    console.print(df.head())

    # 2. Instantiate IngestionAgent (Real instance)
    try:
        agent = IngestionAgent()
        console.print("\n[green]✅ IngestionAgent instantiated.[/green]")
    except Exception as e:
        console.print(f"\n[bold red]❌ Failed to instantiate IngestionAgent: {e}[/bold red]")
        sys.exit(1)

    # 3. Prepare arguments for LLM call
    df_sample_str = df.head(5).to_markdown(index=False)
    target_fields = ["date", "label", "amount", "currency", "supplier_name", "account_code"]
    
    console.print(f"\n[bold]Target Fields:[/bold] {target_fields}")
    console.print("[yellow]⏳ Calling Vertex AI for mapping...[/yellow]")

    # 4. Call _map_columns_with_llm
    try:
        mapping = agent._map_columns_with_llm(df_sample_str, target_fields)
        
        console.print("\n[bold]Raw JSON Response from Gemini:[/bold]")
        console.print(json.dumps(mapping, indent=2, ensure_ascii=False))

        # 5. Verify expectations
        expected_keys = ["date", "label"]
        missing_keys = [k for k in expected_keys if k not in mapping]
        
        if missing_keys:
            console.print(f"\n[bold red]❌ Missing expected keys in mapping: {missing_keys}[/bold red]")
        else:
            console.print("\n[bold green]✅ Essential keys present![/bold green]")
            
        # Check specific mapping logic (Heuristic check)
        # We expect "Date Ecr." -> date, "Libellé écriture" -> label
        # Amount is tricky because of Debit/Credit, LLM might pick one or None if confused.
        if mapping.get("date") == "Date Ecr." and mapping.get("label") == "Libellé écriture":
             console.print("[bold green]✅ Semantic mapping looks correct for Date/Label.[/bold green]")
        else:
             console.print("[bold yellow]⚠️ Semantic mapping might be off, check output.[/bold yellow]")

    except Exception as e:
        console.print(f"\n[bold red]❌ LLM Call Failed: {e}[/bold red]")
        sys.exit(1)

if __name__ == "__main__":
    test_ingestion_live()
