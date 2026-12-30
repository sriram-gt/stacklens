export function dispatch(req, res) {
  return res.json({ tracking_id: req.params.id });
}
