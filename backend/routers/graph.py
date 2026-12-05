from fastapi import APIRouter, HTTPException, BackgroundTasks
import logging

from middleware.auth import CurrentUser
from services.graph_service import graph_service
from services.chroma import get_all_chunks
from database import get_tenant_by_bot_id

router = APIRouter(prefix="/graph", tags=["Knowledge Graph"])
logger = logging.getLogger(__name__)


async def _verify_bot_owner(bot_id: str, user_id: str) -> dict:
    tenant = await get_tenant_by_bot_id(bot_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Bot not found")
    if tenant.get("user_id") != user_id:
        raise HTTPException(status_code=403, detail="Unauthorized access to this bot")
    return tenant


@router.get("/{bot_id}")
async def get_graph(bot_id: str, current_user: CurrentUser):
    """Retrieve the interactive graph data for a specific bot."""
    await _verify_bot_owner(bot_id, current_user["user_id"])
    try:
        return await graph_service.get_graph_data(bot_id)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving graph for {bot_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve knowledge graph")


@router.get("/{bot_id}/visualize")
async def visualize_graph(bot_id: str, current_user: CurrentUser):
    """Generate and return a base64 encoded image of the knowledge graph."""
    await _verify_bot_owner(bot_id, current_user["user_id"])
    try:
        img_b64 = await graph_service.visualize_graph_base64(bot_id)
        if not img_b64:
            return {"status": "empty", "message": "No graph data available for this bot yet."}
        return {"status": "success", "image": img_b64}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error visualizing graph for {bot_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to visualize knowledge graph")


@router.post("/{bot_id}/rebuild")
async def rebuild_graph(bot_id: str, background_tasks: BackgroundTasks, current_user: CurrentUser):
    """
    Trigger a full rebuild of the knowledge graph from all ingested document chunks.
    This runs as a background task.
    """
    tenant = await _verify_bot_owner(bot_id, current_user["user_id"])

    async def process_content():
        try:
            logger.info(f"Starting graph rebuild for bot: {bot_id}")
            chunks = await get_all_chunks(bot_id)

            processed_count = 0
            max_chunks = 50  # Limit for safety

            source_groups = {}
            for c in chunks[:max_chunks]:
                sid = c.get("metadata", {}).get("source_id", "unknown")
                source_groups.setdefault(sid, []).append(c.get("document", ""))

            for sid, text_list in source_groups.items():
                combined_text = "\n".join(text_list)
                count = await graph_service.extract_triplets_from_text(
                    combined_text, bot_id, sid, user_id=tenant.get("user_id", "system")
                )
                processed_count += count

            logger.info(f"Graph rebuild complete for {bot_id}. Extracted {processed_count} triplets.")
        except Exception as e:
            logger.error(f"Error in background graph task: {e}")

    background_tasks.add_task(process_content)
    return {"status": "accepted", "message": "Graph rebuild started in background."}
