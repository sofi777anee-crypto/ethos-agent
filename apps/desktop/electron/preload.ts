import { contextBridge, ipcRenderer, webFrame, webUtils } from 'electron'

// Which translucency the OS can back. Asked synchronously because the renderer
// needs it before its first paint, and answered by main because deciding it
// needs `os.release()` — a sandboxed preload may only require electron, events,
// timers and url, so importing node:os here throws before contextBridge runs
// and takes the ENTIRE bridge down with it (window.ethosDesktop undefined =>
// "Desktop IPC bridge is unavailable"). No reply means no glass, which degrades
// to an ordinary opaque window rather than a page thinned over nothing.
const translucencySupport = ipcRenderer.sendSync('ethos:translucency:support')
const hudWindowing = ipcRenderer.sendSync('ethos:hud:windowing')
const hudNativeDrag = hudWindowing?.nativeDrag === true
const launchFlags = ipcRenderer.sendSync('ethos:launch-flags')

contextBridge.exposeInMainWorld('ethosDesktop', {
  glassSupported: translucencySupport?.glass === true,
  translucencySupported: translucencySupport?.translucency === true,
  // Launch-flag fact: the app was started with --local, so the renderer may
  // show the local-models surfaces. Static for the window's lifetime.
  localModelsEnabled: launchFlags?.localModels === true,
  getConnection: (profile, opts) => ipcRenderer.invoke('ethos:connection', profile, opts),
  // Registry-scoped backend resolution: { connectionId, profile } → descriptor.
  getConnectionFor: payload => ipcRenderer.invoke('ethos:connection:for', payload),
  getProfileRoutes: profiles => ipcRenderer.invoke('ethos:plugin-profile-routes', profiles),
  revalidateConnection: () => ipcRenderer.invoke('ethos:connection:revalidate'),
  touchBackend: profile => ipcRenderer.invoke('ethos:backend:touch', profile),
  getPoolLimits: () => ipcRenderer.invoke('ethos:pool-limits:get'),
  setPoolLimits: limits => ipcRenderer.invoke('ethos:pool-limits:set', limits),
  getGatewayWsUrl: profile => ipcRenderer.invoke('ethos:gateway:ws-url', profile),
  // Registry-scoped fresh WS URL: { connectionId, profile } → result shape of
  // getGatewayWsUrl, minted against that connection's backend.
  getGatewayWsUrlFor: payload => ipcRenderer.invoke('ethos:gateway:ws-url-for', payload),
  // Union agent roster across every registered connection.
  getAgentRoster: () => ipcRenderer.invoke('ethos:agents:roster'),
  openSessionWindow: (sessionId, opts) => ipcRenderer.invoke('ethos:window:openSession', sessionId, opts),
  openSessionInTerminal: (sessionId, opts) => ipcRenderer.invoke('ethos:window:openInTerminal', sessionId, opts),
  openWindow: () => ipcRenderer.invoke('ethos:window:openInstance'),
  openBrowserWindow: tabId => ipcRenderer.invoke('ethos:window:openBrowser', tabId),
  onBrowserPopoutClosed: callback => {
    const listener = (_event, tabId) => callback(tabId)
    ipcRenderer.on('ethos:browser-popout:closed', listener)

    return () => ipcRenderer.removeListener('ethos:browser-popout:closed', listener)
  },
  claimAmbientCue: key => ipcRenderer.invoke('ethos:ambient:claim', key),
  wakeIndicator: {
    getState: () => ipcRenderer.invoke('ethos:wake-indicator:get'),
    setState: state => ipcRenderer.send('ethos:wake-indicator:set', state),
    onState: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('ethos:wake-indicator:state', listener)

      return () => ipcRenderer.removeListener('ethos:wake-indicator:state', listener)
    }
  },
  petOverlay: {
    // Main renderer → main process: window lifecycle + drag. `request` is
    // `{ bounds, screen }`; resolves with the screen bounds it actually used.
    open: request => ipcRenderer.invoke('ethos:pet-overlay:open', request),
    close: () => ipcRenderer.invoke('ethos:pet-overlay:close'),
    setBounds: bounds => ipcRenderer.send('ethos:pet-overlay:set-bounds', bounds),
    setIgnoreMouse: ignore => ipcRenderer.send('ethos:pet-overlay:ignore-mouse', ignore),
    // Flip the overlay focusable (and focus it) while the composer needs keys.
    setFocusable: focusable => ipcRenderer.send('ethos:pet-overlay:set-focusable', focusable),
    // Main renderer → overlay (forwarded by main): push the latest pet state.
    pushState: payload => ipcRenderer.send('ethos:pet-overlay:state', payload),
    // Overlay → main renderer (forwarded by main): pop back in / composer submit.
    control: payload => ipcRenderer.send('ethos:pet-overlay:control', payload),
    // Overlay subscribes to state pushes.
    onState: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('ethos:pet-overlay:state', listener)

      return () => ipcRenderer.removeListener('ethos:pet-overlay:state', listener)
    },
    // Main renderer subscribes to overlay control messages.
    onControl: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('ethos:pet-overlay:control', listener)

      return () => ipcRenderer.removeListener('ethos:pet-overlay:control', listener)
    }
  },
  // HUD mode: the chrome-free floating chat. A full app renderer (own gateway)
  // sized as a floating bar, so it mounts the real composer. Main owns the
  // window; `onChanged` keeps every window's toggle truthful.
  hud: {
    nativeDrag: hudNativeDrag,
    windowing: {
      clientPlacement: hudWindowing?.clientPlacement !== false,
      controlDrag: hudWindowing?.controlDrag === true,
      nativeDrag: hudNativeDrag,
      solid: hudWindowing?.solid === true,
      workspaceTransfer: hudWindowing?.workspaceTransfer === true
    },
    open: request => ipcRenderer.invoke('ethos:hud:open', request),
    close: () => ipcRenderer.invoke('ethos:hud:close'),
    setIgnoreMouse: ignore => ipcRenderer.send('ethos:hud:ignore-mouse', ignore),
    beginMove: () => ipcRenderer.send('ethos:hud:begin-move'),
    endMove: () => ipcRenderer.send('ethos:hud:end-move'),
    moveBy: delta => ipcRenderer.send('ethos:hud:move-by', delta),
    setWorkspaceTransfer: transferring => ipcRenderer.send('ethos:hud:workspace-transfer', transferring),
    setBounds: bounds => ipcRenderer.send('ethos:hud:set-bounds', bounds),
    resetLayout: () => ipcRenderer.invoke('ethos:hud:reset-layout'),
    // Whether the band covers the window below the bar. Main pairs it with the
    // user's translucency setting to decide the native frost (macOS vibrancy /
    // Windows 11 DWM backdrop) — see hudFrostFor.
    setFrost: showing => ipcRenderer.invoke('ethos:hud:frost', showing),
    // The HUD tells main which session it is on; main hands that back to the
    // app window when the HUD closes, so the app can re-home onto it.
    setSession: sessionId => ipcRenderer.send('ethos:hud:session', sessionId),
    onGoto: callback => {
      const listener = (_event, sessionId) => callback(sessionId)
      ipcRenderer.on('ethos:hud:goto', listener)

      return () => ipcRenderer.removeListener('ethos:hud:goto', listener)
    },
    onChanged: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('ethos:hud:changed', listener)

      return () => ipcRenderer.removeListener('ethos:hud:changed', listener)
    },
    // Linux only, and silent elsewhere: where the cursor is, in page
    // coordinates, or null when it has left the window. Stands in for the
    // mousemove that `setIgnoreMouseEvents(true, { forward: true })` delivers on
    // macOS and Windows but not here.
    onCursor: callback => {
      const listener = (_event, point) => callback(point)
      ipcRenderer.on('ethos:hud:cursor', listener)

      return () => ipcRenderer.removeListener('ethos:hud:cursor', listener)
    },
    // Main's game-overlay watch: whether a fullscreen app (a game) is under
    // the HUD, so the renderer can step back to the low-opacity overlay
    // treatment while one owns the screen.
    onGameOverlay: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('ethos:hud:game-overlay', listener)

      return () => ipcRenderer.removeListener('ethos:hud:game-overlay', listener)
    }
  },
  // Quick Entry: the global-hotkey mini composer window. Main owns the OS
  // shortcut + the persisted preference; the quick window only captures text
  // and hands it back, and the primary renderer submits it through the normal
  // prompt path.
  quickEntry: {
    getSettings: () => ipcRenderer.invoke('ethos:quick-entry:settings:get'),
    setSettings: patch => ipcRenderer.invoke('ethos:quick-entry:settings:set', patch),
    submit: payload => ipcRenderer.send('ethos:quick-entry:submit', payload),
    dismiss: () => ipcRenderer.send('ethos:quick-entry:dismiss'),
    // Primary renderer → main → quick window: gateway connection state + the
    // recent-session options the target picker offers. Main caches the latest
    // payload so a freshly spawned quick window starts from truth.
    pushState: payload => ipcRenderer.send('ethos:quick-entry:state', payload),
    // Quick window subscribes to those pushes.
    onState: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('ethos:quick-entry:state', listener)

      return () => ipcRenderer.removeListener('ethos:quick-entry:state', listener)
    },
    // Main → primary renderer: a submit captured by the quick window.
    onSubmit: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('ethos:quick-entry:submit', listener)

      return () => ipcRenderer.removeListener('ethos:quick-entry:submit', listener)
    },
    // Main → quick window: you were just summoned (reset draft + refocus).
    onShown: callback => {
      const listener = () => callback()
      ipcRenderer.on('ethos:quick-entry:shown', listener)

      return () => ipcRenderer.removeListener('ethos:quick-entry:shown', listener)
    }
  },
  getBootProgress: () => ipcRenderer.invoke('ethos:boot-progress:get'),
  getConnectionConfig: profile => ipcRenderer.invoke('ethos:connection-config:get', profile),
  saveConnectionConfig: payload => ipcRenderer.invoke('ethos:connection-config:save', payload),
  applyConnectionConfig: payload => ipcRenderer.invoke('ethos:connection-config:apply', payload),
  testConnectionConfig: payload => ipcRenderer.invoke('ethos:connection-config:test', payload),
  // Opt-in OS-keychain encryption for stored gateway secrets (default off —
  // see secret-storage-policy.ts). get never touches the OS keychain.
  getSecretStorageEncryption: () => ipcRenderer.invoke('ethos:secret-storage:get'),
  setSecretStorageEncryption: (on: boolean) => ipcRenderer.invoke('ethos:secret-storage:set', on),
  // v2 multi-connection registry: named agent sources (local / remote / cloud / ssh).
  connections: {
    list: () => ipcRenderer.invoke('ethos:connections:list'),
    save: payload => ipcRenderer.invoke('ethos:connections:save', payload),
    remove: id => ipcRenderer.invoke('ethos:connections:remove', id),
    setPrimary: id => ipcRenderer.invoke('ethos:connections:set-primary', id),
    setLaunchMode: mode => ipcRenderer.invoke('ethos:connections:set-launch-mode', mode),
    setLastUsed: id => ipcRenderer.invoke('ethos:connections:set-last-used', id),
    test: id => ipcRenderer.invoke('ethos:connections:test', id),
    updateManaged: id => ipcRenderer.invoke('ethos:connections:update-managed', id),
    // Fan out `ethos update` to every eligible registered connection.
    // Optional excludeIds skips rows the caller updates through another path.
    updateAll: options => ipcRenderer.invoke('ethos:connections:update-all', options),
    // Registry lifecycle push (main → renderer): a connection was removed or
    // materially edited, so secondaries scoped to it must be disposed (and,
    // for edits, re-dialed at the new target).
    onChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('ethos:connections:changed', listener)

      return () => ipcRenderer.removeListener('ethos:connections:changed', listener)
    }
  },
  sshConfigHosts: () => ipcRenderer.invoke('ethos:ssh-config:hosts'),
  sshResolveHost: host => ipcRenderer.invoke('ethos:ssh-config:resolve', host),
  probeConnectionConfig: remoteUrl => ipcRenderer.invoke('ethos:connection-config:probe', remoteUrl),
  oauthLoginConnectionConfig: remoteUrl => ipcRenderer.invoke('ethos:connection-config:oauth-login', remoteUrl),
  oauthLogoutConnectionConfig: remoteUrl => ipcRenderer.invoke('ethos:connection-config:oauth-logout', remoteUrl),
  // Ethos Cloud: one portal login powers discovery + silent per-agent sign-in
  // (cloud-auto-discovery Phase 3).
  cloud: {
    status: () => ipcRenderer.invoke('ethos:cloud:status'),
    login: () => ipcRenderer.invoke('ethos:cloud:login'),
    logout: () => ipcRenderer.invoke('ethos:cloud:logout'),
    discover: org => ipcRenderer.invoke('ethos:cloud:discover', org),
    agentSignIn: dashboardUrl => ipcRenderer.invoke('ethos:cloud:agent-sign-in', dashboardUrl)
  },
  profile: {
    get: () => ipcRenderer.invoke('ethos:profile:get'),
    remember: name => ipcRenderer.invoke('ethos:profile:remember', name),
    set: name => ipcRenderer.invoke('ethos:profile:set', name)
  },
  api: request => ipcRenderer.invoke('ethos:api', request),
  notify: payload => ipcRenderer.invoke('ethos:notify', payload),
  requestMicrophoneAccess: () => ipcRenderer.invoke('ethos:requestMicrophoneAccess'),
  readWindowBelow: () => ipcRenderer.invoke('ethos:window:readBelow'),
  readFileDataUrl: filePath => ipcRenderer.invoke('ethos:readFileDataUrl', filePath),
  readFileDataUrlForAttach: filePath => ipcRenderer.invoke('ethos:readFileDataUrlForAttach', filePath),
  dataUrlReadMax: {
    get: () => ipcRenderer.invoke('ethos:data-url-read-max:get'),
    set: maxMb => ipcRenderer.invoke('ethos:data-url-read-max:set', maxMb)
  },
  readFileText: filePath => ipcRenderer.invoke('ethos:readFileText', filePath),
  readPluginSource: (filePath: string) => ipcRenderer.invoke('ethos:readPluginSource', filePath),
  selectPaths: options => ipcRenderer.invoke('ethos:selectPaths', options),
  selectSavePath: options => ipcRenderer.invoke('ethos:selectSavePath', options),
  writeClipboard: text => ipcRenderer.invoke('ethos:writeClipboard', text),
  readClipboard: () => ipcRenderer.invoke('ethos:readClipboard'),
  saveGatewayFile: payload => ipcRenderer.invoke('ethos:saveGatewayFile', payload),
  saveImageFromUrl: url => ipcRenderer.invoke('ethos:saveImageFromUrl', url),
  contextMenuEdit: command => ipcRenderer.invoke('ethos:context-menu:edit', command),
  contextMenuCopyImage: () => ipcRenderer.invoke('ethos:context-menu:copy-image'),
  contextMenuSpellcheck: action => ipcRenderer.invoke('ethos:context-menu:spellcheck', action),
  contextMenuGuestAddWord: payload => ipcRenderer.invoke('ethos:context-menu:guest-add-word', payload),
  onContextMenuSpellcheck: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:context-menu-spellcheck', listener)

    return () => ipcRenderer.removeListener('ethos:context-menu-spellcheck', listener)
  },
  saveImageBuffer: (data, ext, name) => ipcRenderer.invoke('ethos:saveImageBuffer', { data, ext, name }),
  capturePreview: payload => ipcRenderer.invoke('ethos:capturePreview', payload),
  saveClipboardImage: () => ipcRenderer.invoke('ethos:saveClipboardImage'),
  getPathForFile: file => {
    try {
      return webUtils.getPathForFile(file) || ''
    } catch {
      return ''
    }
  },
  normalizePreviewTarget: (target, baseDir) => ipcRenderer.invoke('ethos:normalizePreviewTarget', target, baseDir),
  watchPreviewFile: url => ipcRenderer.invoke('ethos:watchPreviewFile', url),
  watchDirectory: dir => ipcRenderer.invoke('ethos:watchDirectory', dir),
  stopPreviewFileWatch: id => ipcRenderer.invoke('ethos:stopPreviewFileWatch', id),
  setActiveWork: payload => ipcRenderer.send('ethos:active-work', payload),
  setTitleBarTheme: payload => ipcRenderer.send('ethos:titlebar-theme', payload),
  setNativeTheme: mode => ipcRenderer.send('ethos:native-theme', mode),
  setTranslucency: payload => ipcRenderer.send('ethos:translucency', payload),
  setKeepAwake: on => ipcRenderer.send('ethos:keep-awake', on),
  setDisableF12: blocked => ipcRenderer.send('ethos:devtools:disable-f12', blocked),
  setPreviewShortcutActive: active => ipcRenderer.send('ethos:previewShortcutActive', Boolean(active)),
  openExternal: url => ipcRenderer.invoke('ethos:openExternal', url),
  mcpOauth: {
    // One-shot loopback listener for MCP OAuth against remote backends: bind
    // on this machine, hand redirectUri to mcp.servers.oauth.start, then wait
    // for the provider redirect and relay code/state via oauth.callback.
    listen: () => ipcRenderer.invoke('ethos:mcp-oauth:listen'),
    wait: (id, timeoutMs) => ipcRenderer.invoke('ethos:mcp-oauth:wait', id, timeoutMs),
    cancel: id => ipcRenderer.invoke('ethos:mcp-oauth:cancel', id)
  },
  openPreviewInBrowser: url => ipcRenderer.invoke('ethos:openPreviewInBrowser', url),
  reachPreviewUrl: url => ipcRenderer.invoke('ethos:preview:reach', url),
  setActiveConnectionRoute: route => ipcRenderer.send('ethos:connection:active-route', route),
  fetchLinkTitle: url => ipcRenderer.invoke('ethos:fetchLinkTitle', url),
  resolveFavicon: url => ipcRenderer.invoke('ethos:resolveFavicon', url),
  sanitizeWorkspaceCwd: cwd => ipcRenderer.invoke('ethos:workspace:sanitize', cwd),
  settings: {
    getDefaultProjectDir: () => ipcRenderer.invoke('ethos:setting:defaultProjectDir:get'),
    setDefaultProjectDir: dir => ipcRenderer.invoke('ethos:setting:defaultProjectDir:set', dir),
    pickDefaultProjectDir: () => ipcRenderer.invoke('ethos:setting:defaultProjectDir:pick')
  },
  zoom: {
    // Current zoom of this window, as { level, percent }.
    get: () => ipcRenderer.invoke('ethos:zoom:get'),
    // Synchronous zoom factor (1 = 100%). Coordinate math needs it in the
    // same tick as the event it converts, so no IPC round-trip here.
    factor: () => webFrame.getZoomFactor(),
    setPercent: percent => ipcRenderer.send('ethos:zoom:set-percent', percent),
    // Fires on every zoom change, including the Ctrl/Cmd +/-/0 shortcuts,
    // so the settings UI can stay in sync with the keyboard.
    onChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('ethos:zoom:changed', listener)

      return () => ipcRenderer.removeListener('ethos:zoom:changed', listener)
    }
  },
  revealLogs: () => ipcRenderer.invoke('ethos:logs:reveal'),
  getRecentLogs: () => ipcRenderer.invoke('ethos:logs:recent'),
  // Fire-and-forget: persists a renderer error-boundary catch (with component
  // stack) to desktop.log so crashes survive the window (#79428).
  reportRendererError: report => ipcRenderer.send('ethos:logs:renderer-error', report),
  readDir: dirPath => ipcRenderer.invoke('ethos:fs:readDir', dirPath),
  gitRoot: startPath => ipcRenderer.invoke('ethos:fs:gitRoot', startPath),
  revealPath: targetPath => ipcRenderer.invoke('ethos:fs:reveal', targetPath),
  openDir: dirPath => ipcRenderer.invoke('ethos:fs:openDir', dirPath),
  desktopPluginsRoot: () => ipcRenderer.invoke('ethos:fs:desktopPluginsRoot'),
  logsRoot: () => ipcRenderer.invoke('ethos:fs:logsRoot'),
  agentPluginsRoot: () => ipcRenderer.invoke('ethos:fs:agentPluginsRoot'),
  renamePath: (targetPath, newName) => ipcRenderer.invoke('ethos:fs:rename', targetPath, newName),
  writeTextFile: (filePath, content) => ipcRenderer.invoke('ethos:fs:writeText', filePath, content),
  trashPath: targetPath => ipcRenderer.invoke('ethos:fs:trash', targetPath),
  git: {
    worktreeList: repoPath => ipcRenderer.invoke('ethos:git:worktreeList', repoPath),
    worktreeAdd: (repoPath, options) => ipcRenderer.invoke('ethos:git:worktreeAdd', repoPath, options),
    worktreeRemove: (repoPath, worktreePath, options) =>
      ipcRenderer.invoke('ethos:git:worktreeRemove', repoPath, worktreePath, options),
    branchSwitch: (repoPath, branch) => ipcRenderer.invoke('ethos:git:branchSwitch', repoPath, branch),
    branchList: repoPath => ipcRenderer.invoke('ethos:git:branchList', repoPath),
    baseBranchList: repoPath => ipcRenderer.invoke('ethos:git:baseBranchList', repoPath),
    repoStatus: repoPath => ipcRenderer.invoke('ethos:git:repoStatus', repoPath),
    fileDiff: (repoPath, filePath) => ipcRenderer.invoke('ethos:git:fileDiff', repoPath, filePath),
    scanRepos: (roots, options) => ipcRenderer.invoke('ethos:git:scanRepos', roots, options),
    review: {
      list: (repoPath, scope, baseRef) => ipcRenderer.invoke('ethos:git:review:list', repoPath, scope, baseRef),
      diff: (repoPath, filePath, scope, baseRef, staged) =>
        ipcRenderer.invoke('ethos:git:review:diff', repoPath, filePath, scope, baseRef, staged),
      stage: (repoPath, filePath) => ipcRenderer.invoke('ethos:git:review:stage', repoPath, filePath),
      unstage: (repoPath, filePath) => ipcRenderer.invoke('ethos:git:review:unstage', repoPath, filePath),
      revert: (repoPath, filePath) => ipcRenderer.invoke('ethos:git:review:revert', repoPath, filePath),
      revParse: (repoPath, ref) => ipcRenderer.invoke('ethos:git:review:revParse', repoPath, ref),
      commit: (repoPath, message, push) => ipcRenderer.invoke('ethos:git:review:commit', repoPath, message, push),
      commitContext: repoPath => ipcRenderer.invoke('ethos:git:review:commitContext', repoPath),
      push: repoPath => ipcRenderer.invoke('ethos:git:review:push', repoPath),
      shipInfo: repoPath => ipcRenderer.invoke('ethos:git:review:shipInfo', repoPath),
      prList: (repoPath, branches, numbers) =>
        ipcRenderer.invoke('ethos:git:review:prList', repoPath, branches, numbers),
      fetchPrComment: (repoPath, url) => ipcRenderer.invoke('ethos:git:review:fetchPrComment', repoPath, url),
      createPr: repoPath => ipcRenderer.invoke('ethos:git:review:createPr', repoPath)
    }
  },
  terminal: {
    attach: id => ipcRenderer.invoke('ethos:terminal:attach', id),
    cwd: id => ipcRenderer.invoke('ethos:terminal:cwd', id),
    dispose: id => ipcRenderer.invoke('ethos:terminal:dispose', id),
    resize: (id, size) => ipcRenderer.invoke('ethos:terminal:resize', id, size),
    start: options => ipcRenderer.invoke('ethos:terminal:start', options),
    write: (id, data) => ipcRenderer.invoke('ethos:terminal:write', id, data),
    onData: (id, callback) => {
      const channel = `ethos:terminal:${id}:data`
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on(channel, listener)

      return () => ipcRenderer.removeListener(channel, listener)
    },
    onExit: (id, callback) => {
      const channel = `ethos:terminal:${id}:exit`
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on(channel, listener)

      return () => ipcRenderer.removeListener(channel, listener)
    }
  },
  onClosePreviewRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('ethos:close-preview-requested', listener)

    return () => ipcRenderer.removeListener('ethos:close-preview-requested', listener)
  },
  onPreviewNav: callback => {
    const listener = (_event, command) => callback(command)
    ipcRenderer.on('ethos:preview-nav', listener)

    return () => ipcRenderer.removeListener('ethos:preview-nav', listener)
  },
  onOpenFolderRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('ethos:open-folder-requested', listener)

    return () => ipcRenderer.removeListener('ethos:open-folder-requested', listener)
  },
  onOpenUpdatesRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('ethos:open-updates', listener)

    return () => ipcRenderer.removeListener('ethos:open-updates', listener)
  },
  onDeepLink: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:deep-link', listener)

    return () => ipcRenderer.removeListener('ethos:deep-link', listener)
  },
  signalDeepLinkReady: () => ipcRenderer.invoke('ethos:deep-link-ready'),
  probePluginRepo: payload => ipcRenderer.invoke('ethos:plugin:probe', payload),
  installDesktopPlugin: payload => ipcRenderer.invoke('ethos:plugin:installDesktop', payload),
  onWindowStateChanged: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:window-state-changed', listener)

    return () => ipcRenderer.removeListener('ethos:window-state-changed', listener)
  },
  onFocusSession: callback => {
    const listener = (_event, sessionId) => callback(sessionId)
    ipcRenderer.on('ethos:focus-session', listener)

    return () => ipcRenderer.removeListener('ethos:focus-session', listener)
  },
  onNotificationAction: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:notification-action', listener)

    return () => ipcRenderer.removeListener('ethos:notification-action', listener)
  },
  onNotificationActivate: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:notification-activate', listener)

    return () => ipcRenderer.removeListener('ethos:notification-activate', listener)
  },
  onPreviewFileChanged: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:preview-file-changed', listener)

    return () => ipcRenderer.removeListener('ethos:preview-file-changed', listener)
  },
  onBackendExit: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:backend-exit', listener)

    return () => ipcRenderer.removeListener('ethos:backend-exit', listener)
  },
  // Soft gateway-mode apply finished tearing down the primary backend. Renderer
  // should wipe session lists + re-dial without a window reload.
  onConnectionApplied: callback => {
    const listener = () => callback()
    ipcRenderer.on('ethos:connection:applied', listener)

    return () => ipcRenderer.removeListener('ethos:connection:applied', listener)
  },
  onPowerResume: callback => {
    const listener = () => callback()
    ipcRenderer.on('ethos:power-resume', listener)

    return () => ipcRenderer.removeListener('ethos:power-resume', listener)
  },
  // AC ↔ battery transitions; renderers slow their backstop polls on battery.
  getOnBattery: () => ipcRenderer.invoke('ethos:power-battery:get'),
  onBatteryChanged: callback => {
    const listener = (_event, onBattery) => callback(Boolean(onBattery))
    ipcRenderer.on('ethos:power-battery', listener)

    return () => ipcRenderer.removeListener('ethos:power-battery', listener)
  },
  onBootProgress: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:boot-progress', listener)

    return () => ipcRenderer.removeListener('ethos:boot-progress', listener)
  },
  // First-launch bootstrap progress -- emitted by the install.ps1 stage
  // runner in main.ts (apps/desktop/electron/bootstrap-runner.ts).
  // Renderer's install overlay subscribes to live events and queries the
  // current snapshot via getBootstrapState() to recover after a devtools
  // reload mid-bootstrap.
  getBootstrapState: () => ipcRenderer.invoke('ethos:bootstrap:get'),
  continueBootstrapLocal: () => ipcRenderer.invoke('ethos:bootstrap:continue-local'),
  recycleBackend: profile => ipcRenderer.invoke('ethos:backend:recycle', profile),
  resetBootstrap: () => ipcRenderer.invoke('ethos:bootstrap:reset'),
  repairBootstrap: () => ipcRenderer.invoke('ethos:bootstrap:repair'),
  cancelBootstrap: () => ipcRenderer.invoke('ethos:bootstrap:cancel'),
  onBootstrapEvent: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('ethos:bootstrap:event', listener)

    return () => ipcRenderer.removeListener('ethos:bootstrap:event', listener)
  },
  getVersion: () => ipcRenderer.invoke('ethos:version'),
  relaunchApp: () => ipcRenderer.invoke('ethos:app:relaunch'),
  getRemoteDisplayReason: () => ipcRenderer.invoke('ethos:get-remote-display-reason'),
  uninstall: {
    summary: () => ipcRenderer.invoke('ethos:uninstall:summary'),
    run: mode => ipcRenderer.invoke('ethos:uninstall:run', { mode })
  },
  updates: {
    check: () => ipcRenderer.invoke('ethos:updates:check'),
    apply: opts => ipcRenderer.invoke('ethos:updates:apply', opts),
    getBranch: () => ipcRenderer.invoke('ethos:updates:branch:get'),
    setBranch: name => ipcRenderer.invoke('ethos:updates:branch:set', name),
    onProgress: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('ethos:updates:progress', listener)

      return () => ipcRenderer.removeListener('ethos:updates:progress', listener)
    }
  },
  themes: {
    fetchMarketplace: id => ipcRenderer.invoke('ethos:vscode-theme:fetch', id),
    searchMarketplace: query => ipcRenderer.invoke('ethos:vscode-theme:search', query)
  },
  // Find-in-page (Ctrl/Cmd+F): delegates to Electron's
  // webContents.findInPage on the IPC sender's window so a Cmd+F pressed
  // in a secondary session window searches THAT window, not the primary.
  // `onFoundInPage` returns the unsubscribe fn; the renderer wires it via
  // `initFindInPageListener` in store/find-in-page.ts and tears it down
  // when the FindBar unmounts.
  findInPage: (query, options) => ipcRenderer.invoke('ethos:find-in-page', query, options),
  stopFindInPage: () => ipcRenderer.invoke('ethos:stop-find-in-page'),
  onFoundInPage: callback => {
    const listener = (_event, result) => callback(result)
    ipcRenderer.on('ethos:found-in-page', listener)

    return () => ipcRenderer.removeListener('ethos:found-in-page', listener)
  },
  // Main-process `before-input-event` forwards Ctrl/Cmd+F here so renderer
  // can open the FindBar even when the GTK compositor has already grabbed
  // the chord at the windowing layer (#81727).
  onOpenFindBarRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('ethos:open-find-bar', listener)

    return () => ipcRenderer.removeListener('ethos:open-find-bar', listener)
  }
})
