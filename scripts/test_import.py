try:
    from vertexai.generative_models import grounding
    print("Success: from vertexai.generative_models import grounding")
    print(f"Content: {dir(grounding)}")
    print(f"Has GSR: {hasattr(grounding, 'GoogleSearchRetrieval')}")
except ImportError as e:
    print(f"Fail 1: {e}")

try:
    from vertexai.generative_models.grounding import GoogleSearchRetrieval
    print("Success: from vertexai.generative_models.grounding import GoogleSearchRetrieval")
except ImportError as e:
    print(f"Fail 2: {e}")

try:
    import vertexai.preview.generative_models as vpgm
    print(f"Preview Content: {dir(vpgm)}")
except ImportError as e:
    print(f"Fail Preview: {e}")
