import React from "react";
import ReactDOM from "react-dom/client";

import App from "./App";
import MockWorkspace from "./mock/MockWorkspace";
import { ToastProvider } from "./Toast";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {/^\/mock\/workflow\/?$/.test(window.location.pathname)
      ? <MockWorkspace workflowPreview />
      : /^\/mock\/notes\/?$/.test(window.location.pathname)
      ? <MockWorkspace notesPreview />
      : /^\/mock\/?$/.test(window.location.pathname)
      ? <MockWorkspace />
      : <ToastProvider><App /></ToastProvider>}
  </React.StrictMode>,
);
