import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { ReaderNotes } from "./notes/ReaderNotes";

const root = document.getElementById("root");
if (!root) throw new Error("Missing #root element");

createRoot(root).render(
  <StrictMode>
    <ReaderNotes>
      <App />
    </ReaderNotes>
  </StrictMode>,
);
