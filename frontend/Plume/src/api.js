// Loaded one time from main.jsx. Wraps fetch so every call to the backend:
//  1. uses VITE_API_URL (falls back to local dev), so no URL is hardcoded in components
//  2. sends the login token
//  3. kicks user back to the login screen if the token is rejected
const LOCAL = "http://127.0.0.1:5000"; // what the components currently hardcode
const PUBLIC = "https://macbook-air-de-daniel.tailaeda02.ts.net";
const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? LOCAL : PUBLIC);
const originalFetch = window.fetch.bind(window);

window.fetch = async (url, options = {}) => {
    if (typeof url !== "string" || !url.startsWith(LOCAL))
        return originalFetch(url, options); // not our backend, leave untouched

    const   path = url.slice(LOCAL.length);
    const   token = localStorage.getItem("token");
    const   headers = { ...options.headers, ...(token ? { Authorization: `Bearer ${token}` } : {}) };
    const   response = await originalFetch(API + path, { ...options, headers });

    if (path === "/login" && response.ok)
    {
        const   data = await response.clone().json();
        if (data.token) localStorage.setItem("token", data.token); // saved before the caller sees the response
    }
    else if (response.status === 401 && path !== "/login")
    {
        localStorage.removeItem("token");
        localStorage.removeItem("userId");
        window.location.reload(); // token missing/expired -> back to login
    }
    return response;
};
