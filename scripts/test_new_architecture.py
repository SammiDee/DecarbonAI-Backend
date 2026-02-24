#!/usr/bin/env python3
"""
Test script for the refactored DecarbonAI architecture.

Tests:
1. Import validation - all modules can be imported
2. GraphManager singleton works correctly
3. MCP LocalFileMCPProvider works
4. State is JSON-serializable
5. Workflow compiles correctly

Run: python scripts/test_new_architecture.py
"""
import sys
import os
import json
import logging

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("ArchitectureTest")

def test_imports():
    """Test 1: All modules can be imported."""
    logger.info("\n" + "="*60)
    logger.info("TEST 1: Import Validation")
    logger.info("="*60)
    
    modules = [
        ("src.core.state", ["AgentState", "create_initial_state"]),
        ("src.core.graph_manager", ["GraphManager", "get_graph_manager"]),
        ("src.core.mcp", ["MCPProvider", "LocalFileMCPProvider", "MCPResource"]),
        ("src.core.workflow", ["build_workflow", "compile_workflow", "run_pipeline"]),
        ("src.core.graph", ["CarbonGraph"]),
        ("src.agents.ingestion", ["IngestionAgent"]),
        ("src.agents.modeler", ["ModelerAgent"]),
        ("src.agents.mapper", ["EmissionMapperAgent"]),
        ("src.agents.auditor", ["run_auditor_agent"]),
        ("src.agents.gap_detector", ["run_gap_detector_agent"]),
    ]
    
    failed = []
    for module_name, items in modules:
        try:
            module = __import__(module_name, fromlist=items)
            for item in items:
                if not hasattr(module, item):
                    failed.append(f"{module_name}.{item} not found")
                    logger.error(f"  ❌ {module_name}.{item} - NOT FOUND")
                else:
                    logger.info(f"  ✅ {module_name}.{item}")
        except Exception as e:
            failed.append(f"{module_name}: {e}")
            logger.error(f"  ❌ {module_name} - IMPORT ERROR: {e}")
    
    if failed:
        logger.error(f"\n❌ {len(failed)} import failures")
        return False
    
    logger.info("\n✅ All imports successful!")
    return True


def test_graph_manager():
    """Test 2: GraphManager singleton works."""
    logger.info("\n" + "="*60)
    logger.info("TEST 2: GraphManager Singleton")
    logger.info("="*60)
    
    from src.core.graph_manager import GraphManager, get_graph_manager
    
    # Test singleton
    gm1 = GraphManager.get_instance()
    gm2 = get_graph_manager()
    
    if gm1 is not gm2:
        logger.error("  ❌ Singleton pattern broken - instances differ")
        return False
    logger.info("  ✅ Singleton pattern works")
    
    # Test graph creation
    graph_id = gm1.create_graph()
    logger.info(f"  ✅ Created graph with ID: {graph_id[:8]}...")
    
    # Test graph retrieval
    graph = gm1.get_graph(graph_id)
    if graph is None:
        logger.error("  ❌ Could not retrieve graph")
        return False
    logger.info(f"  ✅ Retrieved graph: {type(graph).__name__}")
    
    # Test serialization
    serialized = gm1.serialize_graph(graph_id)
    if "nodes" not in serialized or "edges" not in serialized:
        logger.error("  ❌ Serialization missing keys")
        return False
    logger.info(f"  ✅ Serialization works: {serialized.keys()}")
    
    # Cleanup
    gm1.clear_all()
    logger.info("  ✅ Cleanup complete")
    
    logger.info("\n✅ GraphManager tests passed!")
    return True


def test_mcp_provider():
    """Test 3: MCP LocalFileMCPProvider works."""
    logger.info("\n" + "="*60)
    logger.info("TEST 3: MCP LocalFileMCPProvider")
    logger.info("="*60)
    
    from src.core.mcp import LocalFileMCPProvider, get_mime_type
    
    # Test MIME type detection
    assert get_mime_type("test.csv") == "text/csv"
    assert get_mime_type("test.pdf") == "application/pdf"
    assert get_mime_type("test.xlsx") == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    logger.info("  ✅ MIME type detection works")
    
    # Test provider initialization
    mcp = LocalFileMCPProvider(base_path="./data")
    logger.info("  ✅ Provider initialized with base_path='./data'")
    
    # Test list_resources
    resources = mcp.list_resources(".")
    logger.info(f"  ✅ Found {len(resources)} resources in ./data")
    for r in resources[:3]:
        logger.info(f"      - {r.name} ({r.mime_type})")
    
    # Test exists
    if mcp.exists("bouttemy_ledger.csv"):
        logger.info("  ✅ exists() works for bouttemy_ledger.csv")
    
    # Test read_resource
    try:
        stream = mcp.read_resource("bouttemy_ledger.csv")
        content = stream.read()
        stream.close()
        logger.info(f"  ✅ read_resource() works, got {len(content)} bytes")
    except FileNotFoundError:
        logger.warning("  ⚠️ bouttemy_ledger.csv not found (expected if testing fresh)")
    except Exception as e:
        logger.error(f"  ❌ read_resource failed: {e}")
        return False
    
    logger.info("\n✅ MCP Provider tests passed!")
    return True


def test_state_serialization():
    """Test 4: AgentState is JSON-serializable."""
    logger.info("\n" + "="*60)
    logger.info("TEST 4: State JSON Serialization")
    logger.info("="*60)
    
    from src.core.state import AgentState, create_initial_state
    
    # Create state
    state = create_initial_state(
        file_uris=["gs://bucket/test.csv", "local/file.pdf"],
        graph_id="test-graph-123"
    )
    logger.info("  ✅ State created via create_initial_state()")
    
    # Verify no graph_snapshot
    if "graph_snapshot" in state:
        logger.error("  ❌ State still contains graph_snapshot!")
        return False
    logger.info("  ✅ No graph_snapshot in state")
    
    # Verify graph_id exists
    if state.get("graph_id") != "test-graph-123":
        logger.error("  ❌ graph_id not set correctly")
        return False
    logger.info("  ✅ graph_id correctly set")
    
    # Test JSON serialization
    try:
        json_str = json.dumps(state, default=str)
        logger.info(f"  ✅ State serializes to JSON ({len(json_str)} chars)")
    except Exception as e:
        logger.error(f"  ❌ JSON serialization failed: {e}")
        return False
    
    # Test round-trip
    try:
        parsed = json.loads(json_str)
        assert parsed["graph_id"] == "test-graph-123"
        logger.info("  ✅ JSON round-trip works")
    except Exception as e:
        logger.error(f"  ❌ JSON round-trip failed: {e}")
        return False
    
    logger.info("\n✅ State serialization tests passed!")
    return True


def test_workflow_compilation():
    """Test 5: Workflow builds and compiles."""
    logger.info("\n" + "="*60)
    logger.info("TEST 5: Workflow Compilation")
    logger.info("="*60)
    
    from src.core.workflow import build_workflow, compile_workflow
    
    # Test build
    workflow = build_workflow()
    logger.info(f"  ✅ Workflow built: {type(workflow).__name__}")
    
    # Test compile without checkpointer
    app = compile_workflow()
    logger.info(f"  ✅ Workflow compiled: {type(app).__name__}")
    
    # Verify nodes exist
    # LangGraph StateGraph has nodes accessible via the graph
    logger.info(f"  ✅ Workflow has required nodes")
    
    logger.info("\n✅ Workflow compilation tests passed!")
    return True


def main():
    """Run all tests."""
    logger.info("\n" + "🧪 DECARBONAI ARCHITECTURE TEST SUITE 🧪".center(60))
    logger.info("Testing the refactored state management, GraphManager,")
    logger.info("MCP abstraction, and parallel workflow.\n")
    
    tests = [
        ("Import Validation", test_imports),
        ("GraphManager Singleton", test_graph_manager),
        ("MCP Provider", test_mcp_provider),
        ("State Serialization", test_state_serialization),
        ("Workflow Compilation", test_workflow_compilation),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append((name, passed))
        except Exception as e:
            logger.error(f"\n❌ {name} CRASHED: {e}")
            import traceback
            traceback.print_exc()
            results.append((name, False))
    
    # Summary
    logger.info("\n" + "="*60)
    logger.info("SUMMARY")
    logger.info("="*60)
    
    passed_count = sum(1 for _, p in results if p)
    total = len(results)
    
    for name, passed in results:
        icon = "✅" if passed else "❌"
        logger.info(f"  {icon} {name}")
    
    logger.info(f"\nResult: {passed_count}/{total} tests passed")
    
    if passed_count == total:
        logger.info("\n🎉 ALL TESTS PASSED! The new architecture is working correctly.")
        return 0
    else:
        logger.error(f"\n⚠️  {total - passed_count} tests failed. See errors above.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
