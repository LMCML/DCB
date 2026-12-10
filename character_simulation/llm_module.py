import json
import copy
import asyncio
import requests
import random
import base64
from datetime import datetime
from pathlib import Path
from PicImageSearch.sync import BaiDu
from openai import OpenAI, AsyncOpenAI
from loguru import logger

from data_treating import route_module

KEY = ""
NAME = ""
ADMST = 0
BOT_ID = 0
BOT_NICKNAME = ""
TARGET_TYPE = ""
TARGET_ID = 0
SEARCH_KEY = ""
SYSTEM_CONTENT = ""

client_sync = None
client_async = None
def client_init():
    global client_sync, client_async
    client_sync = OpenAI(api_key=KEY, base_url="https://api.deepseek.com")
    client_async = AsyncOpenAI(api_key=KEY, base_url="https://api.deepseek.com")

history = []
history_for_local = []
save_lock = asyncio.Lock()

def get_apikey():
    return KEY
def get_name():
    return NAME
def get_admst():
    return ADMST
def get_bot_id():
    return BOT_ID
def get_bot_nickname():
    return BOT_NICKNAME
def get_target_type():
    return TARGET_TYPE
def get_target_id():
    return TARGET_ID
def get_search_key():
    return SEARCH_KEY
def get_system_content():
    return SYSTEM_CONTENT
def set_apikey(key):
    global KEY
    KEY = key
def set_name(name):
    global NAME
    NAME = name
def set_admst(admst):
    global ADMST
    ADMST = admst
def set_bot_id(bot_id):
    global BOT_ID
    BOT_ID = bot_id
def set_bot_nickname(bot_nickname):
    global BOT_NICKNAME
    BOT_NICKNAME = bot_nickname
def set_target_type(target_type):
    global TARGET_TYPE
    TARGET_TYPE = target_type
def set_target_id(target_id):
    global TARGET_ID
    TARGET_ID = target_id
def set_search_key(search_key):
    global SEARCH_KEY
    SEARCH_KEY = search_key
def set_system_content(system_content):
    global KEY, NAME, ADMST, BOT_ID, BOT_NICKNAME, TARGET_TYPE, TARGET_ID, SYSTEM_CONTENT
    SYSTEM_CONTENT = system_content.format(KEY=KEY, NAME=NAME, ADMST=ADMST, BOT_ID=BOT_ID, BOT_NICKNAME=BOT_NICKNAME, TARGET_TYPE=TARGET_TYPE, TARGET_ID=TARGET_ID)

def web_search_function(term):
    try:
        logger.info("尝试创建搜索请求")
        ans = requests.post(
            "https://api.deepseek.com/v1/tools/search",
            headers={"Authorization": f"Bearer {KEY}"},
            json={
                "query": term,
                "count": 25
            },
            timeout=60
        )
    except Exception as e:
        logger.error(f"搜索请求错误{e}")
        return "搜索请求错误"
    if ans.status_code == 200:
        try:
            result = ans.json().get("results")
        except Exception as e:
            logger.error(f"搜索数据解析失败{e}")
            return "搜索数据解析失败"
        if not result:
            return "搜索无结果"
        return "\n\n".join(f"[{r.get('title')}]({r.get('url')}):{r.get('summary')}'" for r in result)
    else:
        logger.error(f"搜索失败{ans.status_code}")
        return "搜索失败"
async def web_search(term):
    return await asyncio.to_thread(web_search_function, term)

def web_fetch_function(url, compress):
    try:
        logger.info("尝试创建抓取请求")
        if url[-1] != "/":
            url = f"{url}/"
        ans = requests.post(
            "https://api.deepseek.com/v1/tools/fetch",
            headers={"Authorization": f"Bearer {KEY}"},
            json={"url": url},
            timeout=60
        )
    except Exception as e:
        logger.error(f"抓取请求错误{e}")
        return "抓取请求错误"
    if ans.status_code == 200:
        try:
            result = ans.json()
        except Exception as e:
            logger.error(f"抓取数据解析失败{e}")
            return "抓取数据解析失败"
        if not result.get('content'):
            return "抓取无结果"
        if compress:
            try:
                if len(str(result.get('content'))) < 10000:
                    logger.info("短内容不压缩")
                    return f"(内容短，返回原内容)[{result.get('title')}]:{result.get('content')}"
                logger.info("尝试对抓取内容进行压缩")
                processing = [{
                    "role": "system",
                    "content": "你要对抓取得到的网页内容进行面向语言模型的摘要提炼，摘要的目标长度为10000字以内。网页中的内容过长时会被截断。"
                }]
                if len(str(result.get('content'))) < 100000:
                    processing.append({
                        "role": "user",
                        "content": f"[{result.get('title')}]:{result.get('content')}"
                    })
                else:
                    logger.info("发生抓取内容截断")
                    processing.append({
                        "role": "user",
                        "content": f"[{result.get('title')}]:{result.get('content')[:100000]}(内容过长被截断)"
                    })
                answer = client_sync.chat.completions.create(
                    model="deepseek-flash",
                    messages=processing,
                    timeout=120
                )
                return answer.choices[0].message.content
            except Exception as e:
                logger.error(f"对抓取内容压缩失败{e}")
                if len(str(result.get('content'))) < 100000:
                    return f"(压缩失败，返回原内容)[{result.get('title')}]:{result.get('content')}"
                logger.info("发生抓取内容截断")
                return f"(压缩失败，返回原内容)[{result.get('title')}]:{result.get('content')[:100000]}(内容过长被截断)"
        else:
            if len(str(result.get('content'))) < 100000:
                return f"[{result.get('title')}]:{result.get('content')}"
            logger.info("发生抓取内容截断")
            return f"[{result.get('title')}]:{result.get('content')[:100000]}(内容过长被截断)"
    else:
        logger.error(f"抓取无效{ans.status_code}")
        return "抓取无效"
async def web_fetch(url, compress):
    return await asyncio.to_thread(web_fetch_function, url, compress)

image_received_id = 0
def get_image_received_id():
    global image_received_id
    result = str(image_received_id)
    image_received_id += 1
    if image_received_id > 25:
        image_received_id = 0
    return result
image_received_dictionary = {}
def append_to_image_received_list(img_id, img):
    image_received_dictionary.update({img_id: img})
def image_search_function(img_id, simple):
    if not image_received_dictionary.get(img_id):
        logger.error("无效图片id")
        return "无效图片id"
    if simple == False:
        img_b64 = base64.b64encode(image_received_dictionary.get(img_id).getvalue()).decode("utf-8")
        try:
            logger.info("尝试创建图片搜索请求")
            ans = requests.post(
                url="https://qianfan.baidubce.com/v2/tools/image_similar_info",
                headers={
                    "Authorization": f"Bearer {SEARCH_KEY}",
                    "Content_type": "application/json"
                },
                json={
                    "image": img_b64,
                    "count": 50
                },
                timeout=60
            )
            if ans.status_code == 200:
                if ans.json().get("code") != "0":
                    logger.error(f"图片搜索失败{ans.json().get('code')}")
                    return f"图片搜索失败{ans.json().get('code')}"
                return "\n\n".join(f"图片url:{i.get('objurl')}\n来源url:{i.get('fromurl')}" for i in ans.json().get('result', {}).get('res_data', {}).get('res_items', []))
            else:
                logger.error(f"搜索失败{ans.status_code}")
                return "搜索失败"
        except Exception as e:
            logger.error(f"图片搜索请求错误{e}")
            return "图片搜索请求错误"
    else:
        engine = BaiDu()
        try:
            logger.info("尝试进行图片搜索")
            ans = engine.search(file=image_received_dictionary.get(img_id).getvalue())
            if len(ans.raw) < 5:
                return "\n\n".join(f"图片url:{i.thumbnail}\n来源url:{i.url}" for i in ans.raw)
            return "\n\n".join(f"图片url:{ans.raw[i].thumbnail}\n来源url:{ans.raw[i].url}" for i in range(5))
        except Exception as e:
            logger.error(f"图片搜索失败{e}")
            return "图片搜索失败"
async def image_search(img, simple):
    return await asyncio.to_thread(image_search_function, img, simple)

def expression_send(ex_type):
    logger.info("调用表情工具")
    match ex_type:
        case "angry":
            folder = Path("character_simulation/expression_package/angry")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包angry|||",
                "path": str(expression)
            }
        case "cry":
            folder = Path("character_simulation/expression_package/cry")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包cry|||",
                "path": str(expression)
            }
        case "cute":
            folder = Path("character_simulation/expression_package/cute")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包cute|||",
                "path": str(expression)
            }
        case "disgust":
            folder = Path("character_simulation/expression_package/disgust")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包disgust|||",
                "path": str(expression)
            }
        case "dissatisfied":
            folder = Path("character_simulation/expression_package/dissatisfied")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包dissatisfied|||",
                "path": str(expression)
            }
        case "laugh":
            folder = Path("character_simulation/expression_package/laugh")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包laugh|||",
                "path": str(expression)
            }
        case "scared":
            folder = Path("character_simulation/expression_package/scared")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包scared|||",
                "path": str(expression)
            }
        case "speechless":
            folder = Path("character_simulation/expression_package/speechless")
            expressions = [e for e in folder.iterdir() if e.is_file()]
            expression = random.choice(expressions)
            return {
                "name": "调用工具发送了表情包speechless|||",
                "path": str(expression)
            }
        case "none":
            logger.info("取消表情工具调用")
            return "pass"
        case others:
            logger.error(f"未知参数{others}")
            return "未知参数"

tools = []
def tool_init():
    global tools
    tools = [{
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "当自有信息无法准确回答问题时，进行联网搜索信息。",
            "parameters": {
                "type": "object",
                "properties":{
                    "term": {
                        "type": "string",
                        "description": "提取消息中的关键组成搜索词。"
                    }
                },
                "required": ["term"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "在需要时进行联网并获取链接中的内容。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "需要打开的链接。"
                    },
                    "compress": {
                        "type": "boolean",
                        "description": "是否将获取的目标链接中的内容进行压缩、摘要提取，默认为True。若无被特意要求为“获取全部内容”则选True。"
                    }
                },
                "required": ["url", "compress"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "image_search",
            "description": "对图片进行反向联网搜索，获取相似图片及其来源的链接。",
            "parameters": {
                "type": "object",
                "properties": {
                    "img_id": {
                        "type": "string",
                        "description": "需要搜索的图片的id。"
                    },
                    "simple": {
                        "type": "boolean",
                        "description": f"是否进行弱化的简单图片搜索能力，默认为False。{'当前已配置搜索工具，优先选False' if SEARCH_KEY else '当前未配置搜索工具，优先选True'}。"
                    }
                },
                "required": ["img_id", "simple"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name": "expression_send",
            "description": "当你想要以文字以外的方式表达情感时，或是遇到文字难以言说的情况，在符合提示词规则的前提下，可以发送图像表情来替代情绪或简单的观点表达。图像表情可以连续多次发送以表达情绪的强烈。发送图像表情会覆盖掉输出的'content'回复，文本输出要在工具调用之后的对话里。",
            "parameters": {
                "type": "object",
                "properties": {
                    "ex_type": {
                        "type": "string",
                        "description": "根据情况选择表情类型。若不发送表情则选'none'。",
                        "enum": ["angry", "cry", "cute", "disgust", "dissatisfied", "laugh", "scared", "speechless", "none"]
                    }
                },
                "required": ["ex_type"]
            }
        }
    }]

def load_memory():
    global history, history_for_local
    memory_path = Path(f"character_simulation/memories/{NAME}/{NAME}.json")
    memory_path.parent.mkdir(parents=True, exist_ok=True)
    memory_compressed_path = Path(f"character_simulation/memories/{NAME}/{NAME}_compressed.txt")
    
    if memory_path.exists():
        try:
            with open(memory_path, "r", encoding="utf-8") as m:
                history = json.load(m)
                history_for_local = list(history)
                logger.info("记忆文件读取成功")
                return "load_successful"
        except Exception as e:
            logger.error(f"读取记忆文件失败{e}")
            return "load_failed"
    
    else:
        if not memory_compressed_path.exists():
            history = [{
                "role": "system",
                "content": SYSTEM_CONTENT
            }]
            history_for_local = list(history)
            try:
                with open(memory_path, "w", encoding="utf-8") as m:
                    json.dump(history_for_local, m, ensure_ascii=False, indent=2)
                    logger.info("记忆文件创建成功")
                    return "create_successful"
            except Exception as e:
                logger.error(f"创建记忆文件失败{e}")
                return "create_failed"
        else:
            with open(memory_compressed_path, "r", encoding="utf-8") as m:
                memory_compressed = m.read()
            history = [{
                "role": "system",
                "content": SYSTEM_CONTENT + "\n\n---------\n以下为过往记忆：\n" + memory_compressed 
            }]
            history_for_local = list(history)
            try:
                with open(memory_path, "w", encoding="utf-8") as m:
                    json.dump(history_for_local, m, ensure_ascii=False, indent=2)
                    logger.info("记忆文件创建成功")
                    return "create_successful"
            except Exception as e:
                logger.error(f"创建记忆文件失败{e}")
                return "create_failed"

def save_memory_function(history):
    memory_path = Path(f"character_simulation/memories/{NAME}/{NAME}.json")
    memory_path.parent.mkdir(parents=True, exist_ok=True)
    memory_backup_path = Path(f"character_simulation/memories/{NAME}/{NAME}_backup.json")
    memory_light_path = Path(f"character_simulation/memories/{NAME}/{NAME}_light.json")
    memory_compressed_path = Path(f"character_simulation/memories/{NAME}/{NAME}_compressed.txt")

    if memory_path.exists():
        try:
            memory_path.copy(memory_backup_path)
        except Exception as e:
            logger.error(f"复制备份失败{e}")
    
    try:
        content_saved = json.dumps(history, ensure_ascii=False, indent=2)
        memory_tmp = memory_path.with_name(f"{NAME}.tmp")
        memory_tmp.write_text(content_saved, encoding="utf-8")
        memory_tmp.replace(memory_path)
        logger.info("已存档")
    except Exception as e:
        logger.error(f"记忆内容保存失败{e}")
        return
    
    try:
        history_light = []
        if memory_compressed_path.exists():
            with open(memory_compressed_path, "r", encoding="utf-8") as m:
                memory_compressed = m.read()
            history_light.append({"system_content": f"以下为过往记忆：\n{memory_compressed}"})
        else:
            history_light.append({"system_content": "无过往记忆"})
        for m in history:
            if m.get("role") == "user":
                for c in m.get("content"):
                    if c.get("text") == "这里曾是一张图片":
                        continue
                    elif "当前时间" in c.get("text"):
                        continue
                    else:
                        history_light.append({"user_content": c.get("text")})
            elif m.get("role") == "assistant":
                if m.get("tool_calls"):
                    continue
                if m.get("content").strip() == "，" or m.get("content").strip() == ",":
                    continue
                else:
                    history_light.append({"assistant_content": m.get("content")})
            elif m.get("role") == "tool":
                history_light.append({"tool_content": m.get("content")})
        content_light_saved = json.dumps(history_light, ensure_ascii=False, indent=1)
        memory_light_tmp = memory_light_path.with_name(f"{NAME}_light.tmp")
        memory_light_tmp.write_text(content_light_saved, encoding="utf-8")
        memory_light_tmp.replace(memory_light_path)
    except Exception as e:
        logger.error(f"轻量化记忆内容保存失败{e}")
        return
async def save_memory():
    history_cache = copy.deepcopy(history_for_local)
    async with save_lock:
        return await asyncio.to_thread(save_memory_function, history_cache)

async def completions_created(user_content, user_content_without_image):
    global history, history_for_local
    image_list = []
    history_cache = copy.deepcopy(history)
    history_cache.append({
        "role": "user",
        "content": user_content
    })
    history_for_local_cache = copy.deepcopy(history_for_local)
    history_for_local_cache.append({
        "role": "user",
        "content": user_content_without_image
    })
    while True:
        try:
            answer = await asyncio.wait_for(client_async.chat.completions.create(
                model="deepseek-flash",
                messages=history_cache,
                tools=tools,
                timeout=30
                ), timeout=60
            )
            if not answer.choices[0].message.tool_calls:
                history_cache.append({
                    "role": "assistant",
                    "content": answer.choices[0].message.content,
                    "reasoning_content": answer.choices[0].message.reasoning_content
                })
                history = copy.deepcopy(history_cache)
                history_for_local_cache.append({
                    "role": "assistant",
                    "content": answer.choices[0].message.content,
                    "reasoning_content": answer.choices[0].message.reasoning_content
                })
                history_for_local = copy.deepcopy(history_for_local_cache)
                route_module.sync_history(answer.choices[0].message.content)
                return {
                    "text": answer.choices[0].message.content,
                    "image": image_list
                }

            else:
                tool_call = answer.choices[0].message.model_dump()
                history_cache.append(tool_call)
                history_for_local_cache.append(tool_call)
                for t in tool_call.get("tool_calls"):
                    if t.get("function", {}).get("name") == "web_search":
                        argument = json.loads(t.get("function", {}).get("arguments")).get("term")
                        tool_result = await web_search(argument)
                        history_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": tool_result
                        })
                        history_for_local_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": f"搜索了{argument}"
                        })
                    elif t.get("function", {}).get("name") == "web_fetch":
                        argument = json.loads(t.get("function", {}).get("arguments"))
                        tool_result = await web_fetch(argument.get("url"), argument.get("compress"))
                        history_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": tool_result
                        })
                        history_for_local_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": f"抓取了{argument.get('url')}，内容压缩为{argument.get('compress')}"
                        })
                    elif t.get("function", {}).get("name") == "image_search":
                        argument = json.loads(t.get("function", {}).get("arguments"))
                        tool_result = await image_search(argument.get("img_id"), argument.get("simple"))
                        history_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": tool_result
                        })
                        history_for_local_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": f"搜索了图片{argument.get('img_id')}，搜索简化为{argument.get('simple')}"
                        })
                    elif t.get("function", {}).get("name") == "expression_send":
                        argument = json.loads(t.get("function", {}).get("arguments")).get("ex_type")
                        tool_result = expression_send(argument)
                        if isinstance(tool_result, str):
                            if tool_result == "pass":
                                history_cache.append({
                                    "role": "tool",
                                    "tool_call_id": t.get("id"),
                                    "content": "表情发送取消"
                                })
                                history_for_local_cache.append({
                                    "role": "tool",
                                    "tool_call_id": t.get("id"),
                                    "content": "表情发送取消"
                                })
                            else:
                                history_cache.append({
                                    "role": "tool",
                                    "tool_call_id": t.get("id"),
                                    "content": "参数无效"
                                })
                                history_for_local_cache.append({
                                    "role": "tool",
                                    "tool_call_id": t.get("id"),
                                    "content": "参数无效"
                                })
                        else:
                            history_cache.append({
                                "role": "tool",
                                "tool_call_id": t.get("id"),
                                "content": f"已经发送了一个表情包{argument}"
                            })
                            history_for_local_cache.append({
                                "role": "tool",
                                "tool_call_id": t.get("id"),
                                "content": f"已经发送了一个表情包{argument}"
                            })
                            image_list.append(tool_result)
                    else:
                        history_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": "unknown_tool"
                        })
                        history_for_local_cache.append({
                            "role": "tool",
                            "tool_call_id": t.get("id"),
                            "content": "unknown_tool"
                        })
                        logger.error("出现未知方法调用")
        except Exception as e:
            logger.error(f"创建对话失败{e}")
            return "chat_failed"