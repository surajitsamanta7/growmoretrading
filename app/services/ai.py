"""Optional educational generation. No identity data, portfolio data, tools or order actions."""
import httpx
from fastapi import HTTPException
from app.config import get_settings

GUIDE = {
    'market-order': 'A market order seeks an immediate fill at an available price. In this simulator, a buy fills at the displayed ask and a sell at the bid. It is filled all-or-none; real markets can have slippage, partial fills, and rejected orders.',
    'limit-order': 'A buy limit fills only at or below your limit; a sell limit fills only at or above it. Open buy limits reserve paper cash; open sell limits reserve holdings. A limit is not a guarantee of execution. Cancel an open order to release its reservation.',
    'book-order': 'BOOK in this application means a parked draft, not a standard exchange order type. It reserves no money or shares. Activate it explicitly: a draft with a limit becomes a LIMIT order, and one without a limit becomes a MARKET order.',
    'settlement': 'Settlement is the completion of the transfer of cash and securities after a trade. This demo displays a next-weekday marker and immediately updates paper balances. It does not implement exchange holidays, real clearing, delivery obligations or actual settlement rules.',
    'holdings': 'Holdings are the shares your paper account owns. Available quantity excludes shares reserved by open sell orders. Unrealized profit or loss compares the current quote with your average cost. Realized profit or loss is recorded on a sale. Prices and gains here are simulated.',
    'platform': 'Request access, receive an administrator invitation, submit a fictional profile, and wait for approval. Then use your one-use activation link and temporary password to create a new password. The dashboard supports INR equity paper orders; derivatives and currency instruments are reference-only.'
}

def explain(topic: str) -> dict:
    s = get_settings()
    if s.ai_provider == 'offline':
        return {'mode': 'offline', 'label': 'Built-in guide (not generative AI)', 'text': GUIDE[topic]}
    try:
        response = httpx.post('https://api.openai.com/v1/responses',
            headers={'Authorization': 'Bearer ' + s.openai_api_key},
            json={'model': s.openai_model, 'store': False, 'max_output_tokens': 500,
                  'instructions': 'Explain trading-platform concepts as an educational tutor. Do not recommend investments, predict returns, identify suitable investments, or claim to execute orders. Do not add unsupported platform features. The application is paper-only. Use the supplied platform description and be concise.',
                  'input': 'Explain this concept in plain English, using only this platform context: ' + GUIDE[topic]}, timeout=25)
        response.raise_for_status()
        payload = response.json()
        text = '\n'.join(content.get('text', '') for item in payload.get('output', [])
                         if item.get('type') == 'message' for content in item.get('content', [])
                         if content.get('type') == 'output_text').strip()
        if not text:
            raise ValueError('Empty model output')
        return {'mode': 'openai', 'label': 'AI-generated education; may be inaccurate', 'text': text}
    except Exception as exc:
        raise HTTPException(502, 'The AI service is unavailable. No trading action was performed.') from exc
