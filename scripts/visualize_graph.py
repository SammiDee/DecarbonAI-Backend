#!/usr/bin/env python3
"""
Knowledge Graph Visualization Script
=====================================
Génère une visualisation interactive HTML du Knowledge Graph.

Usage:
    uv run python scripts/visualize_graph.py

Output:
    data/knowledge_graph.html (Interactive visualization)
    data/knowledge_graph.json (JSON export for custom tools)
"""

import json
import pickle
import sys
from pathlib import Path
from datetime import datetime

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import networkx as nx
from rich.console import Console
from rich.table import Table

console = Console()

# Color scheme for node types
NODE_COLORS = {
    "ProcessNode": "#4CAF50",      # Green - Processes
    "ResourceNode": "#2196F3",      # Blue - Resources
    "EmissionFactorNode": "#FF9800", # Orange - Emission Factors
    "CarbonNode": "#F44336",        # Red - Carbon Results
    "SiteNode": "#9C27B0",          # Purple - Sites
    "default": "#607D8B"            # Grey - Unknown
}

NODE_SHAPES = {
    "ProcessNode": "box",
    "ResourceNode": "dot",
    "EmissionFactorNode": "diamond",
    "CarbonNode": "star",
    "SiteNode": "square",
    "default": "dot"
}

EDGE_COLORS = {
    "FLOWS_TO": "#2196F3",
    "MAPPED_TO": "#FF9800",
    "EMITS": "#F44336",
    "default": "#9E9E9E"
}


def load_or_run_pipeline():
    """Load existing graph or run pipeline to generate it."""
    graph_path = Path("data/graph_snapshot.pkl")
    
    if graph_path.exists():
        console.print("[green]📂 Loading saved graph snapshot...[/green]")
        with open(graph_path, "rb") as f:
            return pickle.load(f)
    
    console.print("[yellow]⚠️ No saved graph found. Running pipeline...[/yellow]")
    
    # Import and run pipeline
    from scripts.run_bouttemy_pipeline import main as run_pipeline
    
    # This will run the pipeline and return the final state
    # We need to modify the pipeline to return the graph
    console.print("[red]❌ Graph not saved. Please run the pipeline first with graph saving enabled.[/red]")
    return None


def export_to_pyvis(G: nx.DiGraph, output_path: str = "data/knowledge_graph.html"):
    """Export NetworkX graph to interactive PyVis HTML."""
    try:
        from pyvis.network import Network
    except ImportError:
        console.print("[red]❌ pyvis not installed. Installing...[/red]")
        import subprocess
        subprocess.run(["uv", "pip", "install", "pyvis"], check=True)
        from pyvis.network import Network
    
    # Create PyVis network
    net = Network(
        height="900px",
        width="100%",
        bgcolor="#1a1a2e",
        font_color="white",
        directed=True,
        notebook=False,
        select_menu=True,
        filter_menu=True
    )
    
    # Configure physics
    net.barnes_hut(
        gravity=-5000,
        central_gravity=0.3,
        spring_length=200,
        spring_strength=0.01,
        damping=0.5
    )
    
    # Add nodes
    for node_id, data in G.nodes(data=True):
        node_type = data.get("type", "default")
        node_data = data.get("data")
        
        # Extract label
        if node_data and hasattr(node_data, "label"):
            label = node_data.label
        else:
            label = str(node_id)[:30]
        
        # Build tooltip with audit info
        tooltip_parts = [f"<b>{label}</b>", f"Type: {node_type}"]
        
        if node_data:
            props = getattr(node_data, "properties", {})
            if isinstance(props, dict):
                for k, v in props.items():
                    if v is not None:
                        tooltip_parts.append(f"{k}: {v}")
        
        tooltip = "<br>".join(tooltip_parts)
        
        # Determine size based on type
        size = 25 if node_type == "ProcessNode" else 20 if node_type == "ResourceNode" else 15
        
        net.add_node(
            str(node_id),
            label=label[:25] + "..." if len(label) > 25 else label,
            title=tooltip,
            color=NODE_COLORS.get(node_type, NODE_COLORS["default"]),
            shape=NODE_SHAPES.get(node_type, NODE_SHAPES["default"]),
            size=size
        )
    
    # Add edges
    for source, target, data in G.edges(data=True):
        edge_type = data.get("type", "default")
        
        # Build edge label
        label_parts = []
        if "quantity" in data and data["quantity"]:
            label_parts.append(f"{data['quantity']:.2f}")
        if "unit" in data and data["unit"]:
            label_parts.append(data["unit"])
        
        edge_label = " ".join(label_parts) if label_parts else ""
        
        # Build tooltip
        tooltip_parts = [f"<b>{edge_type}</b>"]
        for k, v in data.items():
            if v is not None and k != "type":
                tooltip_parts.append(f"{k}: {v}")
        
        net.add_edge(
            str(source),
            str(target),
            title="<br>".join(tooltip_parts),
            label=edge_label,
            color=EDGE_COLORS.get(edge_type, EDGE_COLORS["default"]),
            arrows="to",
            width=2
        )
    
    # Add legend as HTML
    legend_html = """
    <div style="position: absolute; top: 10px; left: 10px; background: rgba(0,0,0,0.8); padding: 15px; border-radius: 8px; color: white; font-family: sans-serif;">
        <h3 style="margin: 0 0 10px 0;">🧠 Carbon Knowledge Graph</h3>
        <div style="display: flex; align-items: center; margin: 5px 0;">
            <div style="width: 15px; height: 15px; background: #4CAF50; border-radius: 3px; margin-right: 8px;"></div>
            <span>Process (Étape)</span>
        </div>
        <div style="display: flex; align-items: center; margin: 5px 0;">
            <div style="width: 15px; height: 15px; background: #2196F3; border-radius: 50%; margin-right: 8px;"></div>
            <span>Resource (Flux physique)</span>
        </div>
        <div style="display: flex; align-items: center; margin: 5px 0;">
            <div style="width: 15px; height: 15px; background: #FF9800; transform: rotate(45deg); margin-right: 8px;"></div>
            <span>Emission Factor (ADEME)</span>
        </div>
        <div style="display: flex; align-items: center; margin: 5px 0;">
            <div style="width: 15px; height: 15px; background: #F44336; clip-path: polygon(50% 0%, 61% 35%, 98% 35%, 68% 57%, 79% 91%, 50% 70%, 21% 91%, 32% 57%, 2% 35%, 39% 35%); margin-right: 8px;"></div>
            <span>Carbon (kgCO2e)</span>
        </div>
        <hr style="border-color: #444; margin: 10px 0;">
        <small>🔍 Cliquez sur un nœud pour voir les détails</small>
    </div>
    """
    
    # Save
    net.save_graph(output_path)
    
    # Inject legend into HTML
    with open(output_path, "r") as f:
        html = f.read()
    
    html = html.replace("<body>", f"<body>{legend_html}")
    
    with open(output_path, "w") as f:
        f.write(html)
    
    console.print(f"[green]✅ Interactive graph saved to: {output_path}[/green]")
    return output_path


def export_to_json(G: nx.DiGraph, output_path: str = "data/knowledge_graph.json"):
    """Export graph to JSON format for custom tools."""
    
    nodes = []
    for node_id, data in G.nodes(data=True):
        node_data = data.get("data")
        node_info = {
            "id": str(node_id),
            "type": data.get("type", "Unknown"),
            "label": node_data.label if node_data and hasattr(node_data, "label") else str(node_id),
            "properties": {}
        }
        
        if node_data:
            props = getattr(node_data, "properties", {})
            if isinstance(props, dict):
                node_info["properties"] = {k: str(v) for k, v in props.items() if v is not None}
        
        nodes.append(node_info)
    
    edges = []
    for source, target, data in G.edges(data=True):
        edge_info = {
            "source": str(source),
            "target": str(target),
            "type": data.get("type", "UNKNOWN"),
            "properties": {k: str(v) if v is not None else None for k, v in data.items() if k != "type"}
        }
        edges.append(edge_info)
    
    graph_json = {
        "metadata": {
            "generated_at": datetime.now().isoformat(),
            "node_count": len(nodes),
            "edge_count": len(edges),
            "source": "DecarbonAI POC"
        },
        "nodes": nodes,
        "edges": edges
    }
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(graph_json, f, indent=2, ensure_ascii=False)
    
    console.print(f"[green]✅ JSON export saved to: {output_path}[/green]")
    return output_path


def print_graph_stats(G: nx.DiGraph):
    """Print statistics about the graph."""
    
    console.print("\n[bold cyan]📊 Knowledge Graph Statistics[/bold cyan]\n")
    
    # Count by type
    type_counts = {}
    for _, data in G.nodes(data=True):
        t = data.get("type", "Unknown")
        type_counts[t] = type_counts.get(t, 0) + 1
    
    table = Table(title="Node Types")
    table.add_column("Type", style="cyan")
    table.add_column("Count", style="green", justify="right")
    
    for t, count in sorted(type_counts.items()):
        table.add_row(t, str(count))
    
    table.add_row("[bold]TOTAL[/bold]", f"[bold]{G.number_of_nodes()}[/bold]")
    console.print(table)
    
    # Edge stats
    edge_types = {}
    for _, _, data in G.edges(data=True):
        t = data.get("type", "Unknown")
        edge_types[t] = edge_types.get(t, 0) + 1
    
    table2 = Table(title="Edge Types (Relationships)")
    table2.add_column("Type", style="cyan")
    table2.add_column("Count", style="green", justify="right")
    
    for t, count in sorted(edge_types.items()):
        table2.add_row(t, str(count))
    
    table2.add_row("[bold]TOTAL[/bold]", f"[bold]{G.number_of_edges()}[/bold]")
    console.print(table2)
    
    # Audit trail summary
    console.print("\n[bold yellow]🔍 Audit Trail Preview[/bold yellow]")
    
    # Show some flows with their mappings
    flows_shown = 0
    for node_id, data in G.nodes(data=True):
        if data.get("type") == "ResourceNode" and flows_shown < 5:
            node_data = data.get("data")
            if node_data:
                label = node_data.label
                props = getattr(node_data, "properties", {})
                qty = props.get("quantity", "?")
                unit = props.get("unit", "?")
                
                # Find mapped factor
                factor_label = "❌ Non mappé"
                for succ in G.successors(node_id):
                    succ_data = G.nodes[succ]
                    if succ_data.get("type") == "EmissionFactorNode":
                        factor_obj = succ_data.get("data")
                        if factor_obj:
                            factor_label = f"✅ {factor_obj.label[:40]}"
                
                console.print(f"  • [blue]{label}[/blue] ({qty} {unit}) → {factor_label}")
                flows_shown += 1


def main():
    """Main visualization function."""
    console.print("[bold magenta]🧠 DecarbonAI Knowledge Graph Visualizer[/bold magenta]\n")
    
    # Check if graph was saved by pipeline
    graph_path = Path("data/graph_snapshot.pkl")
    
    if not graph_path.exists():
        console.print("[yellow]⚠️ No saved graph. Running pipeline to generate it...[/yellow]\n")
        
        # Run pipeline and save graph
        from scripts.run_bouttemy_pipeline import main as run_pipeline_main
        
        # We need to modify the pipeline to save the graph
        # For now, let's run it and capture the output
        import subprocess
        result = subprocess.run(
            ["uv", "run", "python", "scripts/run_bouttemy_pipeline.py"],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent.parent
        )
        
        if result.returncode != 0:
            console.print(f"[red]❌ Pipeline failed: {result.stderr}[/red]")
            return
    
    # Load graph
    if graph_path.exists():
        with open(graph_path, "rb") as f:
            G = pickle.load(f)
        console.print(f"[green]✅ Loaded graph from {graph_path}[/green]")
    else:
        console.print("[red]❌ Graph still not found. Please check pipeline.[/red]")
        return
    
    # Print stats
    print_graph_stats(G)
    
    # Export to HTML
    html_path = export_to_pyvis(G, "data/knowledge_graph.html")
    
    # Export to JSON
    json_path = export_to_json(G, "data/knowledge_graph.json")
    
    console.print("\n[bold green]🎉 Visualization complete![/bold green]")
    console.print(f"\n📂 Open [cyan]{html_path}[/cyan] in your browser for interactive exploration.")
    console.print("   [dim]Tip: Use the filter menu to focus on specific node types[/dim]")


if __name__ == "__main__":
    main()

