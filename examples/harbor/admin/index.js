import express from "express"
import { status } from "./status.js"
const app = express()
app.get("/health", status)
export default app
