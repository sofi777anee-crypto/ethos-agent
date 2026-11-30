import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import "./index.css";
import App from "./App";
import { SystemActionsProvider } from "./contexts/SystemActions";
import { I18nProvider } from "./i18n";
import { exposePluginSDK } from "./plugins";
import { ThemeProvider } from "./themes";
import { ETHOS_BASE_PATH } from "./lib/api";
import { SharedConversationPage } from "./pages/SharedConversationPage";

// Expose the plugin SDK before rendering so plugins loaded via <script>
// can access React, components, etc. immediately.
exposePluginSDK();

// Public read-only share pages render outside the app shell so anonymous
// visitors never reach the login redirect.
const shareMatch = window.location.pathname.match(/\/share\/([A-Za-z0-9_-]+)\/?$/);

createRoot(document.getElementById("root")!).render(
  shareMatch ? (
    <SharedConversationPage token={shareMatch[1]} />
  ) : (
  <BrowserRouter basename={ETHOS_BASE_PATH || undefined}>
    <I18nProvider>
      <ThemeProvider>
        <SystemActionsProvider>
          <App />
        </SystemActionsProvider>
      </ThemeProvider>
    </I18nProvider>
  </BrowserRouter>
  ),
);
