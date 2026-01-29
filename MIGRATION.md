# Pickle 到 JSON 迁移方案

## 概述

将配置存储从不安全的 `pickle` 格式迁移到安全的 `JSON` 格式，同时保持向后兼容。

## 修改内容

### 1. 新增 `migrate_pickle_to_json()` 方法

```python
def migrate_pickle_to_json(self):
    """将 pickle 配置文件迁移到 JSON 格式（向后兼容旧版本）"""
    # 迁移插件路径和 Cookie 路径
```

**功能**:
- 检测是否存在 JSON 文件
- 如果 JSON 不存在且 pickle 存在，自动迁移
- 迁移成功后保留 pickle 文件（作为备份）

### 2. 修改 `read_config_info()` 方法

**读取优先级**:
1. 优先读取 JSON 格式
2. 如果 JSON 不存在，回退到读取 pickle（向后兼容）
3. 记录详细的日志信息

### 3. 修改保存方法

- `browse_ext_file()`: 保存为 JSON 格式
- `cookie_path_file()`: 保存为 JSON 格式

## 兼容性保证

### 旧版本升级流程

```
用户使用旧版本（只有 pickle）
    ↓
用户启动新版本
    ↓
自动检测：JSON 不存在，pickle 存在
    ↓
执行迁移：读取 pickle → 保存为 JSON
    ↓
读取配置：优先使用 JSON（pickle 作为备用）
    ↓
保存配置：只保存为 JSON
```

### 文件说明

| 文件 | 状态 | 说明 |
|------|------|------|
| `ext_path.pkl` | 保留 | 旧版配置，升级后可删除 |
| `ext_path.json` | 新增 | 新版配置，主要使用 |
| `cookie_path.pkl` | 保留 | 旧版配置，升级后可删除 |
| `cookie_path.json` | 新增 | 新版配置，主要使用 |

## 安全性提升

### 之前的问题
```python
# pickle 可以执行任意代码
with open('ext_path.pkl', 'rb') as f:
    path = pickle.load(f)  # 危险！
```

### 改进后
```python
# JSON 是安全的文本格式
with open('ext_path.json', 'r', encoding='utf-8') as f:
    data = json.load(f)  # 安全
    path = data.get('path')
```

## 测试验证

已验证以下场景：

1. ✅ 从旧版本迁移（pickle → JSON）
2. ✅ 已有 JSON 时不重复迁移
3. ✅ 读取逻辑优先使用 JSON，回退到 pickle
4. ✅ JSON 格式正确性验证

## 清理建议

升级后可以删除旧的 pickle 文件：

```bash
# 备份旧配置（可选）
cp ext_path.pkl ext_path.pkl.bak
cp cookie_path.pkl cookie_path.pkl.bak

# 确认 JSON 正常后删除
rm ext_path.pkl
rm cookie_path.pkl
```

## JSON 格式示例

### ext_path.json
```json
{
  "path": "/path/to/extensions"
}
```

### cookie_path.json
```json
{
  "path": "/path/to/cookies"
}
```
