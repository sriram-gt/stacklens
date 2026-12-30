import express from "express";
import { dispatch } from "./dispatch";
import { metricsPath } from "deployment-settings";

const gateway = express();
gateway.post("/dispatch/:id", dispatch);
gateway.get(metricsPath, dispatch);
