"""The one read GAVEL makes through the Admin API instead of the MCP server: the flag's environment-default variant
weights. They decide whether Flagsmith's sample ratio check can run at all (docs/SPIKE.md, finding 1)."""

import httpx


async def default_weights(api_url: str, org_api_key: str, env_key: str, feature_id: int) -> dict[int, float] | None:
    """Weight per multivariate option id, or None when it cannot be read: the setup check is then skipped, never
    guessed."""
    try:
        async with httpx.AsyncClient(base_url=api_url.rstrip("/"), timeout=10,
                                     headers={"Authorization": f"Api-Key {org_api_key}"}) as client:
            r = await client.get(f"/api/v1/environments/{env_key}/featurestates/", params={"feature": feature_id})
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    results = r.json().get("results") or []
    if not results:
        return None
    return {v["multivariate_feature_option"]: v["percentage_allocation"]
            for v in results[0].get("multivariate_feature_state_values", [])}
