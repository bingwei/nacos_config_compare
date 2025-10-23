import os
import traceback

import yaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from typing import Dict, Any, List, Tuple
from loguru import logger

# TODO：【你需要修改】将测试/开发环境的域名和线上的域名进行映射
DOMAIN_MAPPINGS = {
    'test->dev': {
        '.test.company.cn': '.dev.company.cn'
    },
    'test->prod': {
        '.test.company.cn': '.company.com'
    }
}

# TODO：【你需要修改】添加账户相关信息的关键字，用于标记需要人工审查的内容
ACCOUNT_RELATED_PATTERNS = [
    "username",
    "password",
    "accessKey",
    "secretKey",
    "credential"
]


# ---------------------

def load_apps():
    all_apps = []
    for file in ["changed_app_list.txt"]:
        app_list_path = os.path.join("./doc", file)
        logger.info(f"加载app列表文件: {app_list_path}, 存在状态: {os.path.exists(app_list_path)}")
        if not os.path.exists(app_list_path):
            raise FileNotFoundError(f"应用列表文件不存在: {app_list_path}")

        with open(app_list_path, "r", encoding="utf-8") as f:
            all_apps.extend([line.strip() for line in f.readlines() if line.strip()])
    return all_apps


def load_changed_app_list(target_app: list = None) -> List[str]:
    """
    从doc/changed_app_list.txt加载应用列表
    """
    if target_app:
        return target_app
    return load_apps()


def load_yaml_config(env: str, app: str) -> Dict[str, Any]:
    """
    加载指定环境和应用的YAML配置文件

    Args:
        env: 环境名称 (dev 或 test)
        app: 应用名称

    Returns:
        配置字典, {file1: data1, file2: data2}
    """
    config_dir = os.path.join("nacos_config", env, app)
    if not os.path.exists(config_dir):
        return {}

    files = os.listdir(config_dir)
    result = {}
    for fn in files:
        config_path = os.path.join(config_dir, fn)

        if not os.path.exists(config_path):
            continue

        try:
            # 使用 ruamel.yaml 来保持标签和注释
            yaml_loader = YAML()
            yaml_loader.preserve_quotes = True

            # 添加以下配置来更好地处理复杂结构
            yaml_loader.constructor.allow_duplicate_keys = False

            with open(config_path, "r", encoding="utf-8") as f:
                loaded_data = yaml_loader.load(f)
                result[fn] = loaded_data if loaded_data is not None else CommentedMap()
        except Exception as e:
            logger.warning(f"警告: 解析 {config_path} 时出错: {e}")
            result[fn] = CommentedMap()
    return result


def _replace_domain(value: Any, mapping_type: str = 'test->dev') -> Any:
    """
    根据环境映射类型替换域名

    Args:
        value: 需要处理的值
        mapping_type: 环境映射类型

    Returns:
        处理后的值
    """
    if isinstance(value, str) and mapping_type in DOMAIN_MAPPINGS:
        domain_mapping = DOMAIN_MAPPINGS[mapping_type]
        for old_domain, new_domain in domain_mapping.items():
            if old_domain in value:
                return value.replace(old_domain, new_domain)
    return value


def _is_account_related(key_path: str) -> bool:
    """
    判断是否为账户相关信息

    Args:
        key_path: 配置项路径

    Returns:
        是否为账户相关信息
    """
    for pattern in ACCOUNT_RELATED_PATTERNS:
        if pattern in key_path.lower():
            return True
    return False


def compare_configs(dev_config: Dict[str, Any], test_config: Dict[str, Any],
                    env_mapping: str = 'test->dev') -> Dict[str, Any]:
    """
    对比test和dev环境的配置

    Args:
        dev_config: dev环境配置 (被修改方)
        test_config: test环境配置 (修改方)
        env_mapping: 环境映射类型

    Returns:
        包含差异信息的字典
    """

    diff_result = {
        "added": {},  # 在test中新增的配置项
        "modified": {},  # 在两个环境中都被修改的配置项
        "deleted": {}  # 在test中删除的配置项（但我们会保留这些项）
    }

    def _is_empty_structure(data: Any) -> bool:
        """更全面的空结构判断"""
        if data is None:
            return True
        if isinstance(data, (dict, list, CommentedMap, CommentedSeq)):
            return len(data) == 0
        if isinstance(data, (str, bytes)):  # 排除空字符串的特殊情况
            return False
        return False

    def _add_account_comment_if_needed(key_path: str, value: Any, parent_dict: Any = None, key: Any = None) -> Any:
        """
        如果是账户相关信息，则添加注释

        Args:
            key_path: 配置项路径
            value: 配置值
            parent_dict: 父级字典（用于添加注释）
            key: 当前键（用于添加注释）
        """
        if _is_account_related(key_path) and parent_dict is not None and key is not None:
            # 为父级字典中的键添加行尾注释
            parent_dict.yaml_add_eol_comment("TODO: 人工检查账户信息", key)
        return value

    def _process_config_value(value: Any, current_path: str, env_mapping: str, parent_dict: Any = None,
                              key: Any = None, depth: int = 0) -> Any:
        """
        处理配置值，包括域名替换和账户提醒检查

        Args:
            value: 配置值
            current_path: 当前路径
            env_mapping: 环境映射类型
            parent_dict: 父级字典（用于添加注释）
            key: 当前键（用于添加注释）
            depth: 递归深度，防止无限递归

        Returns:
            处理后的值
        """
        # 防止无限递归
        if depth > 100:
            logger.warning(f"达到最大递归深度，路径: {current_path}")
            return value

        if isinstance(value, str):
            # 字符串值进行域名替换
            processed_value = _replace_domain(value, env_mapping)
            # 检查是否需要添加账户提醒
            return _add_account_comment_if_needed(current_path, processed_value, parent_dict, key)
        elif isinstance(value, dict) and not isinstance(value, CommentedMap):
            # 字典值递归处理（避免重复包装CommentedMap）
            processed_dict = CommentedMap()
            for k, v in value.items():
                sub_path = f"{current_path}.{k}" if current_path else k
                processed_dict[k] = _process_config_value(v, sub_path, env_mapping, processed_dict, k, depth + 1)
            return processed_dict
        elif isinstance(value, dict) and isinstance(value, CommentedMap):
            # 已经是CommentedMap的直接处理
            for k, v in value.items():
                sub_path = f"{current_path}.{k}" if current_path else k
                value[k] = _process_config_value(v, sub_path, env_mapping, value, k, depth + 1)
            return value
        elif isinstance(value, list) and not isinstance(value, CommentedSeq):
            # 列表值处理（避免重复包装CommentedSeq）
            processed_list = CommentedSeq()
            for i, item in enumerate(value):
                sub_path = f"{current_path}[{i}]" if current_path else f"[{i}]"
                processed_list.append(_process_config_value(item, sub_path, env_mapping, None, None, depth + 1))
            return processed_list
        elif isinstance(value, list) and isinstance(value, CommentedSeq):
            # 已经是CommentedSeq的直接处理
            for i, item in enumerate(value):
                sub_path = f"{current_path}[{i}]" if current_path else f"[{i}]"
                value[i] = _process_config_value(item, sub_path, env_mapping, None, None, depth + 1)
            return value
        else:
            # 其他类型直接返回
            return value

    def _recursive_compare(dev_data: Any, test_data: Any, path: str = "", depth: int = 0) -> Tuple[Dict, Dict, Dict]:
        # 添加深度检查防止无限递归
        if depth > 100:
            logger.warning(f"比较时达到最大递归深度，路径: {path}")
            return {}, {}, {}

        added = {}
        modified = {}
        deleted = {}

        # 处理 None 值的情况（新增对test_data为None的完整结构判断）
        if dev_data is None and test_data is None:
            return added, modified, deleted

        # 优化类型判断逻辑
        if not isinstance(dev_data, type(test_data)):
            # 处理空结构特殊情况
            if _is_empty_structure(dev_data) and (test_data is None or _is_empty_structure(test_data)):
                return added, modified, deleted
            # 类型不同直接视为修改
            processed_test_data = _process_config_value(test_data, path, env_mapping)
            modified[path] = _create_diff_entry(dev_data, processed_test_data)
            return added, modified, deleted

        # 优化后的字典比较逻辑
        if isinstance(dev_data, dict) and isinstance(test_data, dict):
            all_keys = set(dev_data.keys()) | set(test_data.keys())
            for key in all_keys:
                current_path = f"{path}.{key}" if path else key
                dev_val = dev_data.get(key)
                test_val = test_data.get(key)  # 使用get方法避免KeyError

                # 新增键处理
                if key not in dev_data:
                    processed = _process_config_value(test_val, current_path, env_mapping)
                    added[current_path] = processed
                    continue

                # 删除键处理（严格判断test_data中是否存在该键）
                if key not in test_data:
                    if not _is_empty_structure(dev_val):
                        deleted[current_path] = dev_val
                    continue

                # 递归比较子项
                sub_added, sub_modified, sub_deleted = _recursive_compare(
                    dev_val, test_val, current_path, depth + 1
                )
                # 合并差异结果
                added.update(sub_added)
                modified.update(sub_modified)
                deleted.update(sub_deleted)

        # 优化列表比较逻辑（保持原有逻辑）
        elif isinstance(dev_data, list) and isinstance(test_data, list):
            if dev_data != test_data:
                processed_test_data = _process_config_value(test_data, path, env_mapping)
                modified[path] = _create_diff_entry(dev_data, processed_test_data)

        # 基本值比较
        else:
            if dev_data != test_data:
                processed_test_data = _process_config_value(test_data, path, env_mapping)
                modified[path] = _create_diff_entry(dev_data, processed_test_data)

        return added, modified, deleted

    def _create_diff_entry(before, after):
        """创建统一的差异条目格式"""
        entry = {
            "before": before,
            "after": after if not isinstance(after, dict) or "value" not in after else after["value"]
        }
        if isinstance(after, dict) and "comment" in after:
            entry["comment"] = after["comment"]
        return entry

    # 执行递归比较
    added, modified, deleted = _recursive_compare(dev_config, test_config)

    diff_result["added"] = added
    diff_result["modified"] = modified
    diff_result["deleted"] = deleted

    return diff_result


def _add_account_comment_to_value(config: CommentedMap, key_path: str, value: Any) -> None:
    """
    为账户相关信息添加注释

    Args:
        config: 配置字典
        key_path: 键路径
        value: 值
    """
    keys = key_path.split(".")
    current = config

    # 遍历到目标位置的父级
    for key in keys[:-1]:
        if key in current and isinstance(current[key], (CommentedMap, dict)):
            current = current[key]
        else:
            return  # 路径不存在则返回

    # 为最后一个键添加注释
    last_key = keys[-1]
    if last_key in current:
        try:
            current.yaml_add_eol_comment("TODO: 人工检查账户信息", last_key)
        except Exception as e:
            logger.warning(f"为键 {key_path} 添加注释时出错: {e}")


def apply_diff_to_config(original_config_file: str, diff: Dict[str, Any]) -> Any:
    """
    将差异应用到原始配置上，生成最终配置，保持原始格式和顺序

    Args:
        original_config_file: 原始配置文件路径
        diff: 差异信息

    Returns:
        应用差异后的最终配置
    """
    # 使用ruamel.yaml来保持格式和顺序
    yaml_loader = YAML()
    yaml_loader.preserve_quotes = True
    yaml_loader.width = 4096  # 防止自动换行

    # 读取原始配置文件，保持格式
    if os.path.exists(original_config_file):
        with open(original_config_file, "r", encoding="utf-8") as f:
            try:
                original_config = yaml_loader.load(f)
            except Exception as e:
                logger.error(f"解析原始配置文件 {original_config_file} 出错: {traceback.format_exc()}")
                # 如果解析失败，尝试使用普通方式读取
                with open(original_config_file, "r", encoding="utf-8") as fallback_f:
                    original_config = yaml_loader.safe_load(fallback_f) or CommentedMap()
    else:
        original_config = CommentedMap()  # 创建空的有序字典

    # 如果原始配置不是CommentedMap类型，转换为CommentedMap以保持顺序
    if not isinstance(original_config, (CommentedMap, CommentedSeq)) and original_config is not None:
        original_config = convert_to_commented_structure(original_config)

    # 应用修改项（使用test环境的值，因为我们是从test向dev同步）
    if "modified" in diff:
        for key_path, change_info in diff["modified"].items():
            # 处理带有提醒信息的配置项
            logger.warning(f'modified 修改项: {key_path} {change_info}')
            if isinstance(change_info, dict) and "after" in change_info:
                value = change_info["after"]
                # 对修改项也检查是否为账户相关信息
                if _is_account_related(key_path):
                    _add_account_comment_to_value(original_config, key_path, value)
                set_nested_value_in_commented_map(original_config, key_path, value)
            else:
                # 对修改项也检查是否为账户相关信息
                if _is_account_related(key_path):
                    _add_account_comment_to_value(original_config, key_path, change_info)
                set_nested_value_in_commented_map(original_config, key_path, change_info)

    # 应用新增项（test中有但dev中没有的项）
    if "added" in diff:
        for key_path, value in diff["added"].items():
            # 处理带有提醒信息的配置项
            actual_value = value
            logger.warning(f'ADDED 添加项: {key_path} {actual_value}')
            if isinstance(value, dict) and "value" in value:
                actual_value = value["value"]
                # 对新增项检查是否为账户相关信息并添加注释
            if _is_account_related(key_path):
                _add_account_comment_to_value(original_config, key_path, actual_value)
            set_nested_value_in_commented_map(original_config, key_path, actual_value)

    # 处理删除项（从原始配置中删除在test中不存在的项）
    if "deleted" in diff:
        for key_path, value in diff["deleted"].items():
            logger.warning(f'DELETE 删除项: {key_path} {value}')
            delete_nested_value_in_commented_map(original_config, key_path)

    # 注意：对于空结构，我们保留源文件中的所有内容

    return original_config


def convert_to_commented_structure(data: Any) -> Any:
    """
    将普通数据结构转换为CommentedMap/CommentedSeq以保持顺序

    Args:
        data: 原始数据

    Returns:
        转换后的数据结构
    """
    if isinstance(data, dict):
        commented_map = CommentedMap()
        for key, value in data.items():
            commented_map[key] = convert_to_commented_structure(value)
        return commented_map
    elif isinstance(data, list):
        commented_seq = CommentedSeq()
        for item in data:
            commented_seq.append(convert_to_commented_structure(item))
        return commented_seq
    else:
        return data


def set_nested_value_in_commented_map(data: Any, key_path: str, value: Any) -> None:
    """
    在CommentedMap中设置嵌套值，保持原有结构

    Args:
        data: CommentedMap数据结构
        key_path: 点分隔的键路径，如 "a.b.c"
        value: 要设置的值
    """
    if not isinstance(data, (CommentedMap, dict)) or not key_path:
        return

    keys = key_path.split(".")
    current = data

    # 遍历到目标位置
    for key in keys[:-1]:
        if key not in current:
            current[key] = CommentedMap()
        elif not isinstance(current[key], (CommentedMap, dict)):
            current[key] = CommentedMap()
        current = current[key]

    # 设置最后一个键的值
    # 特殊处理：如果值为None且当前位置已存在空结构，则保留原结构
    if value is not None or keys[-1] not in current or not is_empty_structure(current[keys[-1]]):
        current[keys[-1]] = value


def is_empty_structure(data: Any) -> bool:
    """
    判断是否为空结构（空字典或空列表）

    Args:
        data: 要检查的数据

    Returns:
        bool: 是否为空结构
    """
    return (isinstance(data, dict) and len(data) == 0) or \
        (isinstance(data, list) and len(data) == 0) or \
        (isinstance(data, CommentedMap) and len(data) == 0) or \
        (isinstance(data, CommentedSeq) and len(data) == 0)


def delete_nested_value_in_commented_map(data: Any, key_path: str) -> None:
    """
    在CommentedMap中删除嵌套值

    Args:
        data: CommentedMap数据结构
        key_path: 点分隔的键路径，如 "a.b.c"
    """
    if not isinstance(data, (CommentedMap, dict)) or not key_path:
        return

    keys = key_path.split(".")
    current = data

    # 遍历到倒数第二个键
    for key in keys[:-1]:
        if key not in current or not isinstance(current[key], (CommentedMap, dict)):
            return  # 键不存在或不是字典类型，无法继续
        current = current[key]

    # 删除最后一个键
    if keys[-1] in current:
        del current[keys[-1]]


def generate_diff_report(apps: List[str], dest: str, src: str, is_debug: bool = False) -> None:
    """
    为所有应用生成差异报告

    Args:
        apps: 应用列表
        dest: 源环境
        src: 目标环境
        is_debug: 是否为调试模式
    """
    # 确定环境映射类型
    env_mapping = f"{src}->{dest}"  # 例如 "test->dev"

    for idx, app in enumerate(apps):
        logger.info(f"处理应用 {idx + 1}/{len(apps)}. {app}")
        app_report = {}

        try:
            src_config = load_yaml_config(src, app)
            dest_config = load_yaml_config(dest, app)

            app_report[app] = {}

            # 获取所有配置文件名
            all_files = set(dest_config.keys()) | set(src_config.keys())

            for fn in all_files:
                if fn not in dest_config:
                    # 新增的配置文件
                    # 对新增的整个配置文件也进行域名替换处理，并记录账户信息位置
                    processed_test_config = CommentedMap()
                    account_positions = _process_config_for_domain_replacement(
                        src_config[fn], processed_test_config, env_mapping)

                    app_report[app][fn] = {
                        "added": processed_test_config,
                        "modified": {},
                        "deleted": {}
                    }
                elif fn not in src_config:
                    # 删除的配置文件
                    app_report[app][fn] = {
                        "added": {},
                        "modified": {},
                        "deleted": dest_config[fn]
                    }
                else:
                    # 对比配置文件内容，传递环境映射参数
                    diff = compare_configs(dest_config[fn], src_config[fn], env_mapping)

                    # 总是添加到报告中，即使没有差异
                    app_report[app][fn] = diff

            # 总是保存报告，即使应用没有差异
            save_diff_report(app_report, dest, src)

        except Exception as e:
            logger.error(f"处理应用 {app} 时发生错误: {traceback.format_exc()}")

        if is_debug:
            break


def save_diff_report(app_report: Dict[str, Any], src: str, dst: str) -> None:
    """
    将差异报告按照指定目录结构保存为YAML格式
    目录结构: doc/nacos_diff_result_{src}_{dst}/{app_name}/

    Args:
        app_report: 应用差异报告
        src: 源环境
        dst: 目标环境
    """
    # 创建根目录
    root_dir = os.path.join("doc", f"nacos_diff_{dst}_to_{src}")

    # 遍历每个应用
    for app_name, file_diff in app_report.items():
        # 为每个应用创建目录
        app_dir = os.path.join(root_dir, app_name)
        os.makedirs(app_dir, exist_ok=True)

        # 保存差异描述文件
        desc_file = os.path.join(app_dir, "diff_desc.yaml")
        desc_yaml = YAML()
        desc_yaml.preserve_quotes = True
        desc_yaml.width = 4096
        with open(desc_file, "w", encoding="utf-8") as f:
            desc_yaml.dump(file_diff, f)

        # 为每个配置文件生成最终dev配置文件（无论是否有差异）
        _src_path = os.path.join("nacos_config", src, app_name)
        os.makedirs(_src_path, exist_ok=True)
        for fn in os.listdir(_src_path):
            if fn == "diff_desc.yaml":
                continue

            # 生成最终的dev配置文件
            final_config_file = os.path.join(app_dir, fn)
            try:
                # 获取原始dev配置文件路径
                dev_config_path = os.path.join("nacos_config", src, app_name, fn)

                # 查找对应的差异信息
                f_diff = file_diff.get(fn, {"added": {}, "modified": {}, "deleted": {}})

                # 应用差异到原始配置，生成最终配置
                final_config = apply_diff_to_config(dev_config_path, f_diff)

                # 保存最终配置文件，保持原始格式
                output_yaml = YAML()
                output_yaml.preserve_quotes = True
                output_yaml.width = 4096
                with open(final_config_file, "w", encoding="utf-8") as f:
                    output_yaml.dump(final_config, f)

            except Exception as e:
                logger.error(f"生成最终配置文件 {final_config_file} 时出错: {traceback.format_exc()}")

        # 处理在test环境中有但dev环境中没有的新增配置文件
        for fn in os.listdir(os.path.join("nacos_config", dst, app_name)):
            final_config_file = os.path.join(app_dir, fn)
            if os.path.exists(final_config_file):
                continue  # 已经处理过的文件跳过

            # 检查是否在added中有对应的处理过的内容
            if fn in file_diff and "added" in file_diff[fn] and file_diff[fn]["added"]:
                try:
                    # 使用added字段中已经处理过的内容（已包含域名替换和账户标记）
                    added_content = file_diff[fn]["added"]

                    # 保存到最终配置文件
                    output_yaml = YAML()
                    output_yaml.preserve_quotes = True
                    output_yaml.width = 4096
                    with open(final_config_file, "w", encoding="utf-8") as f:
                        output_yaml.dump(added_content, f)
                except Exception as e:
                    logger.error(f"处理新增配置文件 {final_config_file} 时出错: {traceback.format_exc()}")
            else:
                # 如果added中没有内容或者为空，则直接复制test环境的配置文件
                try:
                    # 读取test环境的配置文件
                    test_config_path = os.path.join("nacos_config", dst, app_name, fn)
                    yaml_loader = YAML()
                    yaml_loader.preserve_quotes = True
                    yaml_loader.width = 4096
                    with open(test_config_path, "r", encoding="utf-8") as f:
                        test_config = yaml_loader.load(f)

                    # 保存到最终配置文件
                    output_yaml = YAML()
                    output_yaml.preserve_quotes = True
                    output_yaml.width = 4096
                    with open(final_config_file, "w", encoding="utf-8") as f:
                        output_yaml.dump(test_config, f)
                except Exception as e:
                    logger.error(f"处理新增配置文件 {final_config_file} 时出错: {traceback.format_exc()}")

    logger.info(f"差异报告已保存至目录: {root_dir}")


# 添加辅助函数用于处理嵌套字典
def flatten_dict(d: Dict, parent_key: str = '', sep: str = '.') -> Dict:
    """
    将嵌套字典扁平化

    Args:
        d: 嵌套字典
        parent_key: 父级键名
        sep: 分隔符

    Returns:
        扁平化后的字典
    """
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        else:
            items.append((new_key, v))
    return dict(items)


def set_nested_value(d: Dict, key_path: str, value: Any, sep: str = '.') -> None:
    """
    在嵌套字典中设置值

    Args:
        d: 目标字典
        key_path: 点分隔的键路径
        value: 要设置的值
        sep: 分隔符
    """
    keys = key_path.split(sep)
    current = d
    for key in keys[:-1]:
        if key not in current:
            current[key] = {}
        current = current[key]
    current[keys[-1]] = value


def _process_config_for_domain_replacement(config_data: Any, result: Any, env_mapping: str, path: str = "",
                                           depth: int = 0) -> Dict:
    """
    递归处理配置数据，对其中的域名进行替换，并记录账户相关信息位置

    Args:
        config_data: 原始配置数据
        result: 处理后的结果（应为CommentedMap或CommentedSeq）
        env_mapping: 环境映射类型
        path: 当前路径

    Returns:
        包含账户相关信息位置的字典
    """
    # 防止无限递归
    if depth > 100:
        logger.warning(f"处理域名替换时达到最大递归深度，路径: {path}")
        return {}

    account_info_positions = {}  # 记录账户相关信息的位置

    if isinstance(config_data, dict):
        # 确保result是CommentedMap类型
        if not isinstance(result, CommentedMap):
            # 清空result并确保它有CommentedMap的功能
            if hasattr(result, 'clear'):
                result.clear()

        for key, value in config_data.items():
            current_path = f"{path}.{key}" if path else key
            if isinstance(value, str):
                processed_value = _replace_domain(value, env_mapping)
                result[key] = processed_value
                # 为账户相关信息添加注释
                if _is_account_related(current_path):
                    result.yaml_add_eol_comment("TODO: 人工检查账户信息", key)
                    account_info_positions[current_path] = processed_value
            elif isinstance(value, dict):
                result[key] = CommentedMap()
                sub_account_positions = _process_config_for_domain_replacement(
                    value, result[key], env_mapping, current_path, depth + 1)
                account_info_positions.update(sub_account_positions)
            elif isinstance(value, list):
                result[key] = CommentedSeq()
                # 处理列表中的字符串
                for i, item in enumerate(value):
                    if isinstance(item, str):
                        processed_item = _replace_domain(item, env_mapping)
                        result[key].append(processed_item)
                        # 如果是账户相关信息，添加注释
                        item_path = f"{current_path}[{i}]"
                        if _is_account_related(item_path):
                            result[key].yaml_add_eol_comment("TODO: 人工检查账户信息", i)
                    else:
                        result[key].append(item)
            else:
                result[key] = value
    return account_info_positions


def main(is_debug: bool = False, target_app: list = None, source='test', dest='prod'):
    """

    :param target_app:
    :param is_debug:
    :param source: 以此环境数据为准
    :param dest: 被替换的环境
    :return:
    """
    try:
        # 加载应用列表
        apps = load_changed_app_list(target_app)
        logger.info(f"找到 {len(apps)} 个应用需要对比")

        # 生成差异报告
        generate_diff_report(apps, dest, source, is_debug)

        logger.info("所有配置对比完成!")

    except Exception as e:
        logger.error(f"执行过程中发生错误: {traceback.format_exc()}")
        raise


if __name__ == "__main__":
    # NOTICE：如果不需要变更，则不需要生成新的文件
    main(is_debug=False,
         target_app=None,
         source='test',
         dest='prod')
