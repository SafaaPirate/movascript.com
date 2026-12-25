import re
import os
import sys

# --- MovaScript v1.0 Official Interpreter ---
VAULT_FILE = "mova.vault"
CODE_FILE = "index.mova"

variables = {}
memories = {}
erased_memories = {}
updated_memories = {}
last_var = None
last_input = ""


def parse_value(raw):
    raw = raw.strip()
    if raw.lstrip("-").isdigit():
        return int(raw)
    try:
        return float(raw)
    except ValueError:
        return raw


def load_vault():
    if not os.path.exists(VAULT_FILE):
        return
    section = None
    with open(VAULT_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if line == "variable=":
                section = "var"
            elif line == "memory=":
                section = "mem"
            elif line == "erased memory:=":
                section = "erased"
            elif line == "updated-memory=":
                section = "updated"
            elif "=" in line and not line.endswith("=") and not line.endswith(":="):
                k, v = line.split("=", 1)
                val = parse_value(v)
                if section == "var" and k.startswith("variable#"):
                    variables[k[9:]] = val
                elif section == "mem" and k.startswith("memory#"):
                    memories[k[7:]] = val
                elif section == "erased":
                    erased_memories[k] = val
                elif section == "updated" and k.startswith("keep/updated/memory#"):
                    updated_memories[k[20:]] = val


def save_vault():
    with open(VAULT_FILE, "w") as f:
        f.write("vault-memory-client:\n")
        f.write("variable=\n")
        for k, v in variables.items():
            f.write(f"variable#{k}={v}\n")
        f.write("memory=\n")
        for k, v in memories.items():
            f.write(f"memory#{k}={v}\n")
        f.write("erased memory:=\n")
        for k, v in erased_memories.items():
            f.write(f"{k}={v}\n")
        f.write("updated-memory=\n")
        for k, v in updated_memories.items():
            f.write(f"keep/updated/memory#{k}={v}\n")


def get_value_by_id(id_str, search_memories=True):
    for k, v in variables.items():
        if f"{{{id_str}}}" in k or k == id_str:
            return v
    if search_memories:
        for k, v in memories.items():
            if f"{{{id_str}}}" in k or k == id_str:
                return v
    return 0


def eval_gt_lt(expr_line):
    is_gt = expr_line.startswith("GT")
    expr = expr_line[2:].strip()
    if "{" in expr and "}" in expr:
        id_match = re.search(r"\{(.*?)\}", expr)
        target_num = float(get_value_by_id(id_match.group(1)))
    else:
        target_num = float(expr)

    if str(last_input).lstrip("-").replace(".", "", 1).isdigit():
        current_val = float(last_input)
    elif variables:
        current_val = float(list(variables.values())[-1])
    else:
        current_val = 0.0

    return (current_val > target_num) if is_gt else (current_val < target_num)


def run_lines(lines):
    global last_var, last_input
    i = 0
    while i < len(lines):
        line = lines[i].strip()

        # 1. Skip empty lines & |comments|
        if not line or (line.startswith("|") and line.endswith("|")):
            i += 1
            continue

        # 2. Output: display.text=*...* or display.text=(var)#id{...}
        if line.startswith("display.text="):
            target = line[13:]
            if target.startswith("*") and target.endswith("*"):
                print(target[1:-1])
            elif target.startswith("("):
                clean = target.replace("(", "").replace(")", "")
                if clean in variables:
                    print(variables[clean])
                elif clean in memories:
                    print(memories[clean])
                else:
                    match_id = re.search(r"\{(.*?)\}", clean)
                    if match_id:
                        print(get_value_by_id(match_id.group(1)))
                    else:
                        print(f"[Error: {clean} not found]")
            i += 1

        # 3. Declare Variable
        elif line.startswith("store-variable;") and line.endswith(":"):
            last_var = line[15:-1]
            i += 1

        # 4. Store Value
        elif line.startswith("store-value;") and line.endswith(":"):
            val = line[12:-1]
            if last_var:
                variables[last_var] = parse_value(val)
                save_vault()
            i += 1

        # 4b. Shorthand Store
        elif (line.startswith("store:") and line.endswith(";")) or (line.startswith("store;") and line.endswith(":")):
            raw_val = line[6:-1]
            target_key = last_var if last_var else "default"
            variables[target_key] = parse_value(raw_val)
            save_vault()
            i += 1

        # 5. User Input
        elif line.startswith("input.text=*") and line.endswith("*"):
            prompt = line[12:-1].strip("()")
            last_input = input(f"{prompt}: ")
            i += 1

        # 6. Capture Input
        elif line == "store=info-user-gave;":
            i += 1

        # 7. Save Memory
        elif line.startswith("keep/in/memory#"):
            mem_key = line.split("#", 1)[1]
            memories[mem_key] = parse_value(last_input)
            save_vault()
            i += 1

        # 8. Update Memory
        elif line.startswith("keep/updated/memory#"):
            mem_key = line.split("#", 1)[1]
            new_val = parse_value(last_input)
            if mem_key in memories:
                vault_erase_key = mem_key.replace("id{", "id#{")
                erased_memories[vault_erase_key] = memories[mem_key]
            memories[mem_key] = new_val
            updated_memories[mem_key] = new_val
            save_vault()
            i += 1

        # 9. Erase Memory
        elif line == "erase:":
            if i + 1 < len(lines):
                raw_target = lines[i + 1].strip()
                clean_key = raw_target.replace("#", "")
                if clean_key in memories:
                    erased_memories[raw_target] = memories.pop(clean_key)
                    save_vault()
            i += 2

        # 10. Recall Memory
        elif line.startswith("apply(memory#") and line.endswith(");"):
            mem_key = line[13:-2]
            last_var = mem_key
            i += 1

        # 11. Conditionals
        elif line.startswith("(If)") or line.startswith("(if)"):
            cond_line = lines[i + 1].strip()
            then_line = lines[i + 2].strip()
            passed = False

            if "not-match-memory#" in cond_line:
                mem_key = cond_line.split("#", 1)[1].strip('"')
                passed = (str(last_input) != str(memories.get(mem_key, "")))
            elif "memory#" in cond_line:
                mem_key = cond_line.split("#", 1)[1].strip('"')
                passed = (str(last_input) == str(memories.get(mem_key, "")))
            elif "={" in cond_line:
                v_name, v_val = cond_line.split("={")
                v_name = v_name.strip('"')
                v_val = v_val.rstrip("}")
                actual = get_value_by_id(v_name)
                for k, v in variables.items():
                    if k.lower().startswith(v_name.lower()):
                        actual = v
                passed = (str(actual) == str(v_val))
            elif cond_line.startswith("GT") or cond_line.startswith("LT"):
                passed = eval_gt_lt(cond_line)

            # Collect all consecutive action lines under (then)
            action_lines = []
            j = i + 3
            while j < len(lines):
                nxt = lines[j].strip()
                if not nxt or nxt.startswith(("(If)", "(if)", "operation:<", "End-operation")):
                    break
                action_lines.append(nxt)
                j += 1

            if passed and ("(then)" in then_line):
                run_lines(action_lines)
            i = j

        # 11b. Standalone GT / LT check
        elif line.startswith("GT") or line.startswith("LT"):
            print(eval_gt_lt(line))
            i += 1

        # 12. Operations
        elif line.startswith("operation:<"):
            op_type = line[11:-1]
            block = []
            i += 1
            while i < len(lines) and lines[i].strip() != "End-operation":
                block.append(lines[i].strip())
                i += 1

            if op_type == "math":
                for b_line in block:
                    if b_line.startswith("calculation:"):
                        raw_calc = b_line[12:].strip()
                        if raw_calc.startswith("[") and raw_calc.endswith("]"):
                            expr = raw_calc[1:-1].strip()
                            op, rest = expr.split("=", 1)
                            op = op.strip()
                            left_part, right_part = [x.strip() for x in rest.split("&")]
                            id1 = re.search(r"\{(.*?)\}", left_part).group(1)
                            id2 = re.search(r"\{(.*?)\}", right_part).group(1)
                            v1, v2 = float(get_value_by_id(id1)), float(get_value_by_id(id2))
                            if op == "add":
                                res = v1 + v2
                            elif op == "sub":
                                res = v1 - v2
                            elif op == "mul":
                                res = v1 * v2
                            elif op == "div":
                                res = v1 / v2
                            if res.is_integer():
                                res = int(res)

                variables["math_result"] = res
                save_vault()
                print(res)

            elif op_type == "repeat":
                count = 1
                body = []
                for b_line in block:
                    if b_line.startswith("@intensity-") and b_line.endswith("-"):
                        count = int(b_line[11:-1])
                    else:
                        body.append(b_line)
                for _ in range(count):
                    run_lines(body)

            elif op_type == "forever":
                for _ in range(50):
                    run_lines(block)

            i += 1

        else:
            i += 1


target_file = sys.argv[1] if len(sys.argv) > 1 else CODE_FILE
load_vault()

if os.path.exists(target_file):
    with open(target_file, "r") as file:
        run_lines(file.read().splitlines())
else:
    print(f"Create '{target_file}' to run your MovaScript code!")
