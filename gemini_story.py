"""Optional, on-demand Gemini narration. No keys or prompts are saved."""
import json
import urllib.error
import urllib.request

URL = 'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent'


def check_key(api_key, opener=urllib.request.urlopen):
    """Verify model access without submitting a generation request."""
    request = urllib.request.Request(URL.rsplit(':', 1)[0], headers={'x-goog-api-key': api_key})
    try:
        with opener(request, timeout=10) as response:
            if response.status != 200:
                raise ValueError('Google could not verify access to the Gemini model.')
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403, 404):
            raise ValueError('Google could not verify this key for the Gemini model. Check the key and project in AI Studio.') from None
        raise ValueError('Google is unable to verify the key right now. Try again in a moment.') from None
    except OSError:
        raise ValueError('ClipZura could not reach Google to verify the key.') from None


def generate_story(idea, api_key, opener=urllib.request.urlopen):
    idea = str(idea).strip()
    api_key = str(api_key).strip()
    if not idea or len(idea) > 500:
        raise ValueError('Enter a story idea under 500 characters.')
    if not api_key or len(api_key) > 512 or '\n' in api_key or '\r' in api_key:
        raise ValueError('Enter your Gemini API key.')
    prompt = ('Write an original TikTok Roblox-style town story based on the idea below. '
              'Use a strong "In this town" hook, three characters, a clear twist, and an ending. '
              'Return only a JSON object with keys title and beats. Beats must be an array of exactly '
              'four short narration paragraphs, at most 160 words total. Do not use markdown.\nIdea: ' + idea)
    body = {'contents': [{'parts': [{'text': prompt}]}],
            'generationConfig': {'responseMimeType': 'application/json', 'maxOutputTokens': 1024,
                                 'thinkingConfig': {'thinkingBudget': 0}}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': api_key})
    try:
        with opener(req, timeout=45) as response:
            payload = json.loads(response.read(1024 * 1024))
        text = ''.join(p.get('text', '') for p in payload['candidates'][0]['content']['parts'])
        story = json.loads(text)
        beats = story.get('beats')
        title = story.get('title')
        if not isinstance(title, str) or not isinstance(beats, list) or len(beats) != 4:
            raise ValueError('Gemini returned an incomplete story. Please try again.')
        if not all(isinstance(x, str) and x.strip() for x in beats):
            raise ValueError('Gemini returned an incomplete story. Please try again.')
        beats = [' '.join(x.split()) for x in beats]
        if len(' '.join(beats).split()) > 190 or len('\n\n'.join(beats)) > 2200:
            raise ValueError('Gemini returned a story that is too long. Please try again.')
        return {'title': title.strip()[:90], 'beats': beats}
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403):
            raise ValueError('Gemini could not use that key or model. Check your key and Google AI Studio access.') from None
        if exc.code == 429:
            raise ValueError('Gemini quota is exhausted or rate limited. Try again later.') from None
        raise ValueError('Gemini could not complete the request. Try again later.') from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError('Could not reach Gemini. Check your connection and try again.') from None
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise ValueError('Gemini returned an incomplete story. Please try again.') from None
