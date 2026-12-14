export async function createProject(data) {
    const res = await fetch('/api/projects/', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    });
    return res.json();
}

export async function searchSources(projectId, query) {
    const res = await fetch(`/api/search/?q=${encodeURIComponent(query)}`);
    return res.json();
}
