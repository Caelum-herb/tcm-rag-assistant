import dashscope
from langchain.schema import Document


def external_web_search(user_query: str, api_key: str):
    """调用阿里DashScope联网搜索（enable_search增强），返回外网补充文档列表"""
    dashscope.api_key = api_key
    try:
        resp = dashscope.Generation.call(
            model="qwen-flash",
            messages=[{"role": "user", "content": f"请联网搜索并总结：{user_query}"}],
            enable_search=True,
            result_format="message",
            max_tokens=500,       # 约束输出长度，减少token消耗
            temperature=0.3,      # 低温稳定输出，避免发散
        )
        if resp.status_code == 200 and resp.output:
            choices = resp.output.get("choices", [])
            content = choices[0]["message"]["content"] if choices else ""
            if content:
                print(f"🌐 外部联网搜索完成，获取补充资料 {len(content)} 字符")
                return [Document(
                    page_content=content,
                    metadata={"source": "外网搜索:DashScope联网搜索", "data_type": "web_search"}
                )]
            return []
        # 非200状态码：暴露真实原因，避免用户不知道为什么搜索为空
        _code = getattr(resp, "code", "Unknown")
        _msg = getattr(resp, "message", str(resp))
        if resp.status_code == 403 or "quota" in str(_code).lower() or "额度" in str(_msg):
            print(f"【外部搜索失败】DashScope 免费额度已耗尽（{_code}），请登录阿里云控制台充值或关闭『仅使用免费额度』模式")
        else:
            print(f"【外部搜索失败】status={resp.status_code} code={_code} message={_msg}")
        return []
    except Exception as e:
        print(f"【外部搜索接口异常】{str(e)}，跳过外网补充")
        return []
