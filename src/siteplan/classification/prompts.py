"""
Prompts for CLIP classification.
"""

from ..common.config import load_pipeline_config

# Default positive prompts (site plan indicators)
DEFAULT_POSITIVE_PROMPTS = [
    "architectural site plan",
    "building site plan drawing",
    "property site plan with buildings",
    "site layout plan",
    "site development plan",
    "land development plan",
    "building footprint plan",
    "architectural floor plan view from above",
    "property boundary with structures",
    "construction site plan",
    "landscape architecture plan",
    "parking lot layout plan",
    "subdivision plat map",
    "zoning map with buildings",
]

# Default negative prompts (non-site plan indicators)
DEFAULT_NEGATIVE_PROMPTS = [
    "company logo",
    "corporate logo",
    "signature",
    "handwritten signature",
    "chart graph",
    "pie chart",
    "bar chart",
    "line graph",
    "table spreadsheet",
    "data table",
    "photograph of people",
    "portrait photo",
    "group photo",
    "text document",
    "typed document",
    "decorative border",
    "ornamental frame",
    "header footer",
    "page header",
    "watermark",
    "stamp seal",
    "official seal",
    "QR code barcode",
    "QR code",
    "barcode",
    "icon clipart",
    "small icon",
    "decorative icon",
    "screenshot of software",
    "computer interface",
    "photograph of building exterior",
    "street photograph",
    "aerial photograph",
]


def get_positive_prompts() -> list[str]:
    """
    Get positive prompts for site plan classification.
    
    Returns:
        List of positive text prompts
    """
    config = load_pipeline_config()
    cls_config = config.get("classification", {})
    
    return cls_config.get("positive_texts", DEFAULT_POSITIVE_PROMPTS)


def get_negative_prompts() -> list[str]:
    """
    Get negative prompts for non-site plan classification.
    
    Returns:
        List of negative text prompts
    """
    config = load_pipeline_config()
    cls_config = config.get("classification", {})
    
    return cls_config.get("negative_texts", DEFAULT_NEGATIVE_PROMPTS)


def format_prompt(template: str, **kwargs) -> str:
    """
    Format a prompt template with variables.
    
    Args:
        template: Prompt template string
        **kwargs: Variables to substitute
        
    Returns:
        Formatted prompt string
    """
    return template.format(**kwargs)


def get_classification_threshold() -> float:
    """
    Get the classification threshold.
    
    Returns:
        Threshold value for site_plan classification
    """
    config = load_pipeline_config()
    cls_config = config.get("classification", {})
    
    return cls_config.get("threshold", 0.15)
