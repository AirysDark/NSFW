"""Image-generation adapter.

PythonAnywhere does not provide GPUs, so full diffusion models can be extremely
slow or exceed web-request timeouts. This adapter fails clearly until configured.
Reference conditioning depends on the selected model and workflow.
"""
import os
from pathlib import Path

class EngineUnavailable(RuntimeError):
    pass

def generate_image(*, face_reference, composition_reference, prompt,
                   negative_prompt, output_dir, image_id):
    engine = os.environ.get("IMAGE_ENGINE", "disabled").lower()
    if engine == "disabled":
        raise EngineUnavailable(
            "No image engine is configured. PythonAnywhere does not provide GPUs; "
            "configure a compatible CPU model/workflow in engine.py, or use a "
            "GPU-capable host for practical diffusion generation."
        )
    if engine == "diffusers_cpu":
        return _generate_diffusers_cpu(
            face_reference, composition_reference, prompt,
            negative_prompt, output_dir, image_id
        )
    raise EngineUnavailable(f"Unknown IMAGE_ENGINE value: {engine}")

def _generate_diffusers_cpu(face_reference, composition_reference, prompt,
                            negative_prompt, output_dir, image_id):
    """Experimental CPU img2img adapter; Photo 2 drives composition.
    Photo 1 is NOT identity-conditioned by this basic adapter.
    """
    model_id = os.environ.get("DIFFUSERS_MODEL_ID")
    if not model_id:
        raise EngineUnavailable("Set DIFFUSERS_MODEL_ID to a model you have rights to use.")
    try:
        import torch
        from diffusers import AutoPipelineForImage2Image
        from PIL import Image
    except ImportError as exc:
        raise EngineUnavailable("Install compatible torch, diffusers, transformers and accelerate packages.") from exc

    pipe = AutoPipelineForImage2Image.from_pretrained(
        model_id, torch_dtype=torch.float32, safety_checker=None
    )
    pipe.to("cpu")
    with Image.open(composition_reference) as im:
        init_image = im.convert("RGB")
    init_image.thumbnail((768, 768))
    result = pipe(
        prompt=prompt,
        negative_prompt=negative_prompt or None,
        image=init_image,
        strength=float(os.environ.get("IMG2IMG_STRENGTH", "0.45")),
        guidance_scale=float(os.environ.get("GUIDANCE_SCALE", "7")),
        num_inference_steps=int(os.environ.get("INFERENCE_STEPS", "15")),
    ).images[0]
    out = Path(output_dir) / f"{image_id}.png"
    result.save(out, format="PNG")
    return out
