import * as React from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/host-grotesk";
import "@fontsource-variable/geist-mono";
import "./review.css";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
