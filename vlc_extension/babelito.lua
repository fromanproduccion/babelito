-- Babelito - Extensión de VLC para subtítulos en tiempo real en español
-- Idiomas soportados: Automático, Inglés, Alemán, Chino, Japonés y Francés -> Español
-- Repositorio: https://github.com/fromanproduccion/babelito

local HOST = "127.0.0.1"
local PORT = 8765

local dlg = nil
local lang_dropdown = nil
local model_dropdown = nil
local save_srt_check = nil
local status_label = nil

local is_active = false
local last_uri = ""

local LANGUAGES = {
    { id = 1, code = "auto", label = "Automático (detectar idioma)" },
    { id = 2, code = "es",   label = "Español → Español (Transcribir)" },
    { id = 3, code = "en",   label = "Inglés → Español" },
    { id = 4, code = "de",   label = "Alemán → Español" },
    { id = 5, code = "zh",   label = "Chino → Español" },
    { id = 6, code = "ja",   label = "Japonés → Español" },
    { id = 7, code = "fr",   label = "Francés → Español" },
}

local MODELS = {
    { id = 1, code = "small",          label = "Rápido (small - Recomendado)" },
    { id = 2, code = "base",           label = "Ligero (base)" },
    { id = 3, code = "medium",         label = "Equilibrado (medium)" },
    { id = 4, code = "tiny",           label = "Ultra rápido (tiny)" },
    { id = 5, code = "large-v3-turbo", label = "Alta precisión (large-v3-turbo)" },
}

function descriptor()
    return {
        title = "Babelito (Subtítulos en vivo → Español)",
        version = "1.0.0",
        author = "fromanproduccion",
        url = "https://github.com/fromanproduccion/babelito",
        shortdesc = "Babelito",
        description = "Subtitula en tiempo real en español cualquier video en inglés, alemán, chino, japonés o francés.",
        capabilities = { "input-listener", "playing-listener" }
    }
end

local function url_encode(str)
    if str == nil then return "" end
    str = tostring(str)
    str = string.gsub(str, "\n", "\r\n")
    str = string.gsub(str, "([^%w %-%_%.%~])", function(c)
        return string.format("%%%02X", string.byte(c))
    end)
    str = string.gsub(str, " ", "+")
    return str
end

local function http_request(method, path, params)
    local fd = vlc.net.connect_tcp(HOST, PORT)
    if not fd or fd < 0 then
        return false, "No se pudo conectar con el motor Babelito (ejecutá start_babelito.bat primero)."
    end

    local body = ""
    if params then
        local parts = {}
        for k, v in pairs(params) do
            table.insert(parts, url_encode(k) .. "=" .. url_encode(v))
        end
        body = table.concat(parts, "&")
    end

    local req = method .. " " .. path .. " HTTP/1.1\r\n"
        .. "Host: " .. HOST .. ":" .. tostring(PORT) .. "\r\n"
        .. "Connection: close\r\n"

    if method == "POST" then
        req = req .. "Content-Type: application/x-www-form-urlencoded\r\n"
            .. "Content-Length: " .. tostring(#body) .. "\r\n"
            .. "\r\n" .. body
    else
        req = req .. "\r\n"
    end

    vlc.net.send(fd, req)

    local chunks = {}
    local guard = 0
    local empty_retries = 0
    while guard < 128 do
        guard = guard + 1
        if vlc.net.poll then
            local p = { [fd] = vlc.net.POLLIN }
            vlc.net.poll(p)
        end
        local data = vlc.net.recv(fd, 4096)
        if data and #data > 0 then
            table.insert(chunks, data)
            empty_retries = 0
        elseif #chunks == 0 and empty_retries < 40 then
            empty_retries = empty_retries + 1
            if vlc.misc and vlc.misc.mwait and vlc.misc.mdate then
                vlc.misc.mwait(vlc.misc.mdate() + 25000)
            else
                local t0 = os.clock()
                while os.clock() - t0 < 0.025 do end
            end
        else
            break
        end
    end
    vlc.net.close(fd)

    local response = table.concat(chunks)
    if #response == 0 then
        return false, "Sin respuesta del servidor Babelito."
    end

    local ok = string.find(response, "HTTP/1%.[01] 200") ~= nil
    return ok, response
end

local function get_vlc_state()
    local item = vlc.input.item()
    if not item then
        return nil, 0, true
    end
    local uri = item:uri() or ""
    local input = vlc.object.input()
    local time_sec = 0
    if input then
        -- En VLC 3.x, "time" está en microsegundos
        local raw_time = vlc.var.get(input, "time")
        if raw_time and raw_time > 0 then
            time_sec = raw_time / 1000000.0
        end
    end
    local status = vlc.playlist.status()
    local paused = (status == "paused" or status == "stopped")
    return uri, time_sec, paused
end

local function selected_code(dropdown, list, fallback)
    if not dropdown then return fallback end
    local val = dropdown:get_value()
    for _, entry in ipairs(list) do
        if entry.id == val then
            return entry.code
        end
    end
    return fallback
end

local function set_status(msg)
    if status_label then
        status_label:set_text(msg)
    end
end

local function sleep_seconds(sec)
    local t0 = os.clock()
    while os.clock() - t0 < sec do end
end

local function try_launch_babelito_exe()
    local local_appdata = os.getenv("LOCALAPPDATA")
    local exe_paths = {}
    if local_appdata and local_appdata ~= "" then
        table.insert(exe_paths, local_appdata .. "\\Babelito\\Babelito.exe")
    end
    local prog_files = os.getenv("ProgramFiles")
    if prog_files and prog_files ~= "" then
        table.insert(exe_paths, prog_files .. "\\Babelito\\Babelito.exe")
    end

    for _, exe in ipairs(exe_paths) do
        local f = io.open(exe, "rb")
        if f then
            f:close()
            os.execute('start "" "' .. exe .. '"')
            return true
        end
    end
    return false
end

local function ensure_engine_running()
    local ok = http_request("GET", "/api/health", nil)
    if ok then
        return true
    end
    if try_launch_babelito_exe() then
        set_status("Iniciando motor Babelito...")
        for _ = 1, 10 do
            sleep_seconds(0.5)
            local ready = http_request("GET", "/api/health", nil)
            if ready then
                return true
            end
        end
    end
    return false
end

function on_start_click()
    local uri, time_sec, paused = get_vlc_state()
    if not uri or uri == "" then
        set_status("Abrí y reproducí un video en VLC antes de iniciar Babelito.")
        return
    end

    if not ensure_engine_running() then
        set_status("Motor no detectado. Instalá Babelito-Setup.exe o ejecutá Babelito.exe.")
        return
    end

    local lang = selected_code(lang_dropdown, LANGUAGES, "auto")
    local model = selected_code(model_dropdown, MODELS, "small")
    local save_srt = (save_srt_check and save_srt_check:get_checked()) and "1" or "0"

    set_status("Conectando con Babelito...")
    local ok, resp = http_request("POST", "/api/start", {
        uri = uri,
        time_sec = string.format("%.2f", time_sec),
        language = lang,
        model = model,
        paused = paused and "1" or "0",
        save_srt = save_srt,
    })

    if ok then
        is_active = true
        last_uri = uri
        set_status("Activo (" .. lang .. " → es). Los subtítulos aparecen en el overlay de Babelito.")
        if vlc.osd and vlc.osd.message then
            vlc.osd.message("Babelito activado → Español", vlc.osd.channel_register(), "top-right", 2500000)
        end
    else
        is_active = false
        set_status("Error: " .. tostring(resp))
    end
end

function on_sync_click()
    if not is_active then
        on_start_click()
        return
    end
    local uri, time_sec, paused = get_vlc_state()
    if not uri or uri == "" then
        set_status("No hay ningún video reproduciéndose.")
        return
    end
    local ok, resp = http_request("POST", "/api/sync", {
        time_sec = string.format("%.2f", time_sec),
        paused = paused and "1" or "0",
    })
    if ok then
        set_status(string.format("Sincronizado en %.1fs.", time_sec))
    else
        set_status("Error al sincronizar: " .. tostring(resp))
    end
end

function on_stop_click()
    is_active = false
    http_request("POST", "/api/stop", {})
    set_status("Detenido. Si activaste .srt, el archivo quedó guardado junto al video.")
end

function activate()
    dlg = vlc.dialog("Babelito — Subtítulos en tiempo real → Español")

    dlg:add_label("<b>Idioma del video:</b>", 1, 1, 1, 1)
    lang_dropdown = dlg:add_dropdown(2, 1, 2, 1)
    for _, item in ipairs(LANGUAGES) do
        lang_dropdown:add_value(item.label, item.id)
    end

    dlg:add_label("<b>Modelo Whisper:</b>", 1, 2, 1, 1)
    model_dropdown = dlg:add_dropdown(2, 2, 2, 1)
    for _, item in ipairs(MODELS) do
        model_dropdown:add_value(item.label, item.id)
    end

    save_srt_check = dlg:add_check_box("Guardar archivo .es.babelito.srt junto al video", true, 1, 3, 3, 1)

    dlg:add_button("▶ Iniciar subtítulos", on_start_click, 1, 4, 1, 1)
    dlg:add_button("⟳ Sincronizar ahora", on_sync_click, 2, 4, 1, 1)
    dlg:add_button("■ Detener", on_stop_click, 3, 4, 1, 1)

    status_label = dlg:add_label("Verificando conexión con Babelito...", 1, 5, 3, 1)

    if ensure_engine_running() then
        set_status("Conectado al motor Babelito. Pulsá '▶ Iniciar subtítulos'.")
    else
        set_status("Motor no detectado. Ejecutá Babelito-Setup.exe o start_babelito.bat.")
    end
end

function playing_changed()
    if not is_active then return end
    local _, time_sec, paused = get_vlc_state()
    http_request("POST", "/api/sync", {
        time_sec = string.format("%.2f", time_sec),
        paused = paused and "1" or "0",
    })
end

function input_changed()
    if not is_active then return end
    local uri = get_vlc_state()
    if uri and uri ~= "" and uri ~= last_uri then
        on_start_click()
    end
end

function deactivate()
    if is_active then
        on_stop_click()
    end
    if dlg then
        dlg:delete()
        dlg = nil
    end
end

function close()
    vlc.deactivate()
end
