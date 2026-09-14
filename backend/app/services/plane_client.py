import httpx


class PlaneClient:
    """Thin wrapper over a self-hosted Plane instance's REST API, scoped to
    one workspace. Auth is the X-API-Key header (Plane's Personal/Workspace
    Access Token scheme) — see https://developers.plane.so/api-reference."""

    def __init__(self, base_url: str, workspace_slug: str, api_token: str):
        self.base_url = base_url.rstrip("/")
        self.workspace_slug = workspace_slug
        self._headers = {"X-API-Key": api_token, "Content-Type": "application/json"}

    def _url(self, path: str) -> str:
        return f"{self.base_url}/api/v1/workspaces/{self.workspace_slug}{path}"

    def _request(self, method: str, path: str, **kwargs) -> dict:
        response = httpx.request(method, self._url(path), headers=self._headers, timeout=30.0, **kwargs)
        response.raise_for_status()
        return response.json() if response.content else {}

    def list_projects(self) -> list[dict]:
        return self._request("GET", "/projects/").get("results", [])

    def create_project(self, name: str, identifier: str, module_view: bool = True) -> dict:
        return self._request("POST", "/projects/", json={"name": name, "identifier": identifier, "module_view": module_view})

    def list_modules(self, project_id: str) -> list[dict]:
        result = self._request("GET", f"/projects/{project_id}/modules/")
        return result.get("results", result) if isinstance(result, dict) else result

    def create_module(self, project_id: str, name: str) -> dict:
        return self._request("POST", f"/projects/{project_id}/modules/", json={"name": name})

    def list_states(self, project_id: str) -> list[dict]:
        result = self._request("GET", f"/projects/{project_id}/states/")
        return result.get("results", result) if isinstance(result, dict) else result

    def create_issue(self, project_id: str, **fields) -> dict:
        return self._request("POST", f"/projects/{project_id}/issues/", json=fields)

    def update_issue(self, project_id: str, issue_id: str, **fields) -> dict:
        return self._request("PATCH", f"/projects/{project_id}/issues/{issue_id}/", json=fields)

    def link_issue_to_module(self, project_id: str, module_id: str, issue_id: str) -> None:
        self._request("POST", f"/projects/{project_id}/modules/{module_id}/module-issues/", json={"issues": [issue_id]})
