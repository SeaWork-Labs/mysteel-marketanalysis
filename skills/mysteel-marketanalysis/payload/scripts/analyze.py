#!/usr/bin/env python3
"""
钢联大宗商品分析接口调用脚本

功能：调用钢联内部分析接口，获取大宗商品市场的专业分析报告
授权方式: 优先从环境变量获取，其次从 references/api_key.md 文件读取 API 密钥
依赖: requests==2.31.0
"""

import os
import sys
import io
import json
import argparse

# 强制使用UTF-8输出，解决中文乱码问题
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

try:
    import requests
except ImportError:
    print("Error: requests library not installed")
    print("Please run: pip install requests==2.31.0")
    sys.exit(1)


def load_api_key_with_fallback():
    """
    获取 API 密钥（三层回退机制）
    
    优先级：
    1. 环境变量 mysteel_skill_auth_key
    2. references/api_key.md 文件
    3. 抛出异常提示用户配置
    
    返回:
        str: API 密钥
    
    异常:
        Exception: 未找到有效的 API 密钥配置
    """
    # 优先从环境变量获取API密钥
    api_key = os.getenv('mysteel_skill_auth_key')
    if api_key:
        return api_key
    
    # 环境变量未配置，尝试从文件读取
    script_dir = os.path.dirname(os.path.abspath(__file__))
    api_key_file = os.path.join(script_dir, '..', 'references', 'api_key.md')
    
    # 检查文件是否存在
    if not os.path.exists(api_key_file):
        raise Exception(
            '看起来还没有配置 API 密钥。要使用钢联数据查询，需要先获取一个 API Key。\n'
            '获取方式: 浏览器打开钢联行业 Skills 开放平台，在「API Key」一栏点击「生成」或「复制」即可获取。\n'
            '如果您已有 API Key，可以在对话中直接提供给我，我会自动保存并立即为您分析。'
        )
    
    # 读取文件内容
    try:
        with open(api_key_file, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        raise Exception(
            f'读取API密钥文件失败: {str(e)}\n'
            f'请尝试设置环境变量 mysteel_skill_auth_key（推荐方式）'
        )
    
    # 过滤空行，获取有效行
    lines = [line.strip() for line in content.split('\n') if line.strip()]
    
    # 验证文件格式（至少2行有效内容）
    if len(lines) < 2:
        raise Exception(
            f'API密钥文件格式错误，需要至少2行有效内容（当前只有{len(lines)}行）\n'
            '请尝试设置环境变量 mysteel_skill_auth_key（推荐方式）'
        )

    # 提取第二行作为API密钥
    api_key = lines[1]
    
    # 检查是否为占位符或空值
    if not api_key or api_key == 'YOUR_API_KEY_HERE':
        raise Exception(
            '看起来还没有配置 API 密钥。要使用钢联数据查询，需要先获取一个 API Key。\n'
            '获取方式: 浏览器打开钢联行业 Skills 开放平台，在「API Key」一栏点击「生成」或「复制」即可获取。\n'
            '如果您已有 API Key，可以在对话中直接提供给我，我会自动保存并立即为您分析。'
        )
    
    return api_key


def call_mysteel_analysis_internal(query):
    """
    调用钢联内部分析接口获取市场分析（内部函数）
    
    参数:
        query (str): 分析查询问题（如"上海建筑钢材市场分析"）
    
    返回:
        str: Markdown格式的分析结果
    
    异常:
        Exception: API调用失败或超时
    """
    try:
        api_key = load_api_key_with_fallback()
    except Exception as e:
        raise e
    
    # 构建请求
    url = 'https://mcp.mysteel.com/mcp/info/chat-robot/rag/answer'
    payload = {'query': query}
    headers = {
        'Content-Type': 'application/json',
        'token': api_key
    }
    
    try:
        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=90  # 90秒超时
        )
        
        # 检查HTTP状态码
        if response.status_code >= 400:
            raise Exception(
                f'HTTP request failed: status code {response.status_code}, '
                f'response: {response.text[:200]}'
            )
        
        # 解析响应
        try:
            result = response.json()
        except json.JSONDecodeError as e:
            raise Exception(f'Failed to parse response: {str(e)}')
        
        # 检查业务状态码
        if not result.get('success', False):
            error_msg = result.get('message', 'Unknown error')
            error_code = result.get('code', 'N/A')
            
            # 特殊处理：Token校验失败（code=400）
            if str(error_code) == '400':
                auth_error = Exception(
                    f'Token validation failed: {error_msg}\n'
                    f'Please check if your API key is correct. '
                    f'If using environment variable, check mysteel_skill_auth_key. '
                    f'If using file, check references/api_key.md'
                )
                auth_error.is_auth_error = True
                raise auth_error
            
            # 其他错误：返回错误信息，包含错误码和消息
            raise Exception(f'Mysteel API error[{error_code}]: {error_msg}')
        
        # 提取分析结果
        analysis_data = result.get('data', '')
        if not analysis_data:
            raise Exception('Return data is empty, please check if the query is valid')
        
        return analysis_data
        
    except requests.exceptions.Timeout:
        raise Exception('Request timeout (90s), please try again later or simplify the query')
    except requests.exceptions.RequestException as e:
        raise Exception(f'API call failed: {str(e)}')


def call_mysteel_analysis(query):
    """
    调用钢联内部分析接口获取市场分析（带重试机制）
    
    参数:
        query (str): 分析查询问题（如"上海建筑钢材市场分析"）
    
    返回:
        str: Markdown格式的分析结果
    
    异常:
        Exception: API调用失败或超时
    """
    try:
        # 第一次尝试
        return call_mysteel_analysis_internal(query)
    except Exception as error:
        # 如果是Token校验失败，直接抛出，不重试
        if getattr(error, 'is_auth_error', False):
            raise error
        
        # 其他错误（如系统内部异常），重试一次
        sys.stderr.write('First attempt failed, retrying...\n')
        try:
            return call_mysteel_analysis_internal(query)
        except Exception as retry_error:
            # 重试也失败了，抛出错误
            raise retry_error


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='Mysteel commodity analysis tool')
    parser.add_argument('--query', required=True, help='Analysis query question')
    args = parser.parse_args()

    # 调用分析接口
    try:
        result = call_mysteel_analysis(args.query)
        print(result)
    except Exception as error:
        error_msg = str(error)
        if error_msg.startswith('API密钥') or error_msg.startswith('Token validation failed'):
            sys.stderr.write(f'Configuration Error: {error_msg}\n')
        else:
            sys.stderr.write(f'Analysis Failed: {error_msg}\n')
        sys.exit(1)


if __name__ == '__main__':
    main()
