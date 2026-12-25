
import os
import re
import sys

# MovaScript v1.0 Interpreter

VAULT_FILE = "mova.vault"
CODE_FILE = "index.mova"

variables = {}
memories = {}
erased_memories = {}
updated_memories = {}

last_var = None
last_input = ""
last_recalled = None
last_value = None


# --------------------------------------------------
# 1. VALUE HANDLING
# --------------------------------------------------

def parse_value(raw):
    raw = str(raw).strip()

    if re.fullmatch(r"[+-]?\d+", raw):
        return int(raw)

    try:
        return float(raw)
    except ValueError:
        return raw


def numeric_value(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def normalize_memory_key(key):
    key = str(key).strip()
    return key.replace("#{", "{", 1)


def extract_memory_key(reference):
    match = re.search(r"memory#([^;\s\"')]+)", reference)

    if not match:
        return None

    return normalize_memory_key(match.group(1))


# --------------------------------------------------
# 2. VAULT LOADING
# --------------------------------------------------

def load_vault():
    if not os.path.exists(VAULT_FILE):
        return

    section = None

    with open(VAULT_FILE, "r", encoding="utf-8") as file:
        for raw_line in file:
            line = raw_line.strip()

            if not line:
                continue

            if line == "vault-memory-client:":
                continue

            if line == "variable=":
                section = "variable"
                continue

            if line == "memory=":
                section = "memory"
                continue

            if line == "erased memory:=":
                section = "erased"
                continue

            if line == "updated-memory=":
                section = "updated"
                continue

            if "=" not in line:
                continue

            key, raw_value = line.split("=", 1)
            value = parse_value(raw_value)

            if section == "variable" and key.startswith("variable#"):
                variables[key[len("variable#"):]] = value

            elif section == "memory" and key.startswith("memory#"):
                memories[
                    normalize_memory_key(key[len("memory#"):])
                ] = value

            elif section == "erased":
                erased_memories[key] = value

            elif section == "updated" and key.startswith(
                "keep/updated/memory#"
            ):
                updated_memories[
                    normalize_memory_key(
                        key[len("keep/updated/memory#"):]
                    )
                ] = value


# --------------------------------------------------
# 3. VAULT SAVING
# --------------------------------------------------

def save_vault():
    with open(VAULT_FILE, "w", encoding="utf-8") as file:
        file.write("vault-memory-client:\n")

        file.write("variable=\n")
        for key, value in variables.items():
            file.write(f"variable#{key}={value}\n")

        file.write("memory=\n")
        for key, value in memories.items():
            file.write(f"memory#{key}={value}\n")

        file.write("erased memory:=\n")
        for key, value in erased_memories.items():
            file.write(f"{key}={value}\n")

        file.write("updated-memory=\n")
        for key, value in updated_memories.items():
            file.write(f"keep/updated/memory#{key}={value}\n")


# --------------------------------------------------
# 4. VARIABLE AND MEMORY ID RESOLUTION
# --------------------------------------------------

def lookup_id(identifier, source):
    identifier = str(identifier).strip()

    if not identifier:
        return None

    matches = []

    for key, value in source.items():
        key = str(key)

        if key == identifier:
            matches.append(value)
            continue

        if re.search(
            r"id\{" + re.escape(identifier) + r"\}",
            key
        ):
            matches.append(value)

    if len(matches) == 1:
        return matches[0]

    return None


def resolve_reference(reference):
    reference = str(reference).strip()
    reference = reference.strip('"').strip("'")

    # Remove the documented display wrapper.
    if reference.startswith("(variable)"):
        reference = reference[len("(variable)"):]

    # variable#id{...}value
    if reference.startswith("variable#"):
        match = re.search(r"id\{([^{}]+)\}", reference)

        if match:
            return lookup_id(match.group(1), variables)

        key = reference[len("variable#"):]

        if key in variables:
            return variables[key]

        return None

    # memory#nameid{...}
    if reference.startswith("memory#"):
        key = normalize_memory_key(
            reference[len("memory#"):]
        )

        return memories.get(key)

    # id{...}
    id_match = re.fullmatch(r"id\{([^{}]+)\}", reference)

    if id_match:
        identifier = id_match.group(1)

        value = lookup_id(identifier, variables)

        if value is not None:
            return value

        return lookup_id(identifier, memories)

    # Direct variable name.
    if reference in variables:
        return variables[reference]

    # Direct memory key.
    if reference in memories:
        return memories[reference]

    # A reference containing an ID.
    id_match = re.search(r"id\{([^{}]+)\}", reference)

    if id_match:
        identifier = id_match.group(1)

        value = lookup_id(identifier, variables)

        if value is not None:
            return value

        return lookup_id(identifier, memories)

    return None


# --------------------------------------------------
# 5. GT / LT COMPARISONS
# --------------------------------------------------

def get_current_value():
    input_number = numeric_value(last_input)

    if input_number is not None:
        return input_number

    if last_var and last_var in variables:
        value = numeric_value(variables[last_var])

        if value is not None:
            return value

    if last_value is not None:
        value = numeric_value(last_value)

        if value is not None:
            return value

    if variables:
        value = numeric_value(list(variables.values())[-1])

        if value is not None:
            return value

    return None


def eval_gt_lt(expression):
    expression = expression.strip()

    is_greater = expression.startswith("GT")

    if not (
        expression.startswith("GT")
        or expression.startswith("LT")
    ):
        return False

    target = expression[2:].strip()

    if not target:
        print("[Error: Missing GT/LT comparison target]")
        return False

    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", target):
        target_value = parse_value(target)
    else:
        target_value = resolve_reference(target)

    target_number = numeric_value(target_value)
    current_number = get_current_value()

    if target_number is None or current_number is None:
        print("[Error: Invalid GT/LT comparison value]")
        return False

    if is_greater:
        return current_number > target_number

    return current_number < target_number


# --------------------------------------------------
# 6. MATH OPERATIONS
# --------------------------------------------------

def calculate_expression(raw_calc):
    raw_calc = raw_calc.strip()

    if not (
        raw_calc.startswith("[")
        and raw_calc.endswith("]")
    ):
        print("[Error: Invalid calculation syntax]")
        return None

    expression = raw_calc[1:-1].strip()

    if "=" not in expression or "&" not in expression:
        print("[Error: Invalid calculation expression]")
        return None

    operation, operands = expression.split("=", 1)
    operation = operation.strip()

    parts = operands.split("&")

    if len(parts) != 2:
        print("[Error: Exactly two operands are required]")
        return None

    left = parts[0].strip()
    right = parts[1].strip()

    value1 = resolve_reference(left)
    value2 = resolve_reference(right)

    if value1 is None or value2 is None:
        print("[Error: Calculation reference not found]")
        return None

    number1 = numeric_value(value1)
    number2 = numeric_value(value2)

    if number1 is None or number2 is None:
        print("[Error: Math operations require numeric values]")
        return None

    if operation == "add":
        result = number1 + number2

    elif operation == "sub":
        result = number1 - number2

    elif operation == "mul":
        result = number1 * number2

    elif operation == "div":
        if number2 == 0:
            print("[Error: Division by zero]")
            return None

        result = number1 / number2

    else:
        print(f"[Error: Unknown math operation: {operation}]")
        return None

    if result.is_integer():
        result = int(result)

    return result


# --------------------------------------------------
# 7. CONDITIONAL EVALUATION
# --------------------------------------------------

def evaluate_condition(header, condition_line):
    condition_line = condition_line.strip()

    # Positive memory matching.
    if "match" in header.lower():
        if condition_line == "..":
            print("[Error: Replace the '..' placeholder]")
            return False

        memory_key = extract_memory_key(condition_line)

        if memory_key is None:
            print("[Error: Invalid memory match reference]")
            return False

        if memory_key not in memories:
            print(f"[Error: Memory '{memory_key}' not found]")
            return False

        return str(last_input) == str(memories[memory_key])

    # Negative memory matching.
    if "not-match-memory#" in condition_line:
        memory_key = extract_memory_key(condition_line)

        if memory_key is None:
            print("[Error: Invalid negative memory reference]")
            return False

        if memory_key not in memories:
            return True

        return str(last_input) != str(memories[memory_key])

    # Ordinary memory matching.
    if "memory#" in condition_line:
        memory_key = extract_memory_key(condition_line)

        if memory_key is None or memory_key not in memories:
            return False

        return str(last_input) == str(memories[memory_key])

    # Variable equality:
    # "Score"={100}
    if "={" in condition_line:
        match = re.fullmatch(
            r'\s*"?([^"]+?)"?\s*=\{(.*)\}\s*',
            condition_line
        )

        if not match:
            print("[Error: Invalid variable comparison]")
            return False

        variable_name = match.group(1).strip()
        expected = parse_value(match.group(2))

        if variable_name not in variables:
            print(f"[Error: Variable '{variable_name}' not found]")
            return False

        return str(variables[variable_name]) == str(expected)

    # GT / LT.
    if condition_line.startswith(("GT", "LT")):
        return eval_gt_lt(condition_line)

    print("[Error: Unknown conditional expression]")
    return False


# --------------------------------------------------
# 8. DISPLAY AND INPUT
# --------------------------------------------------

def display_value(target):
    target = target.strip()

    if target.startswith("*") and target.endswith("*"):
        print(target[1:-1])
        return

    # display.text=(variable)
    # display.text=(variable)#id{...}
    if target.startswith("(variable)"):
        reference = target[len("(variable)"):]
        value = resolve_reference("variable#" + reference)

        if value is not None:
            print(value)
        else:
            print("[Error: Variable reference not found]")

        return

    # display.text=(variable-name)
    if target.startswith("(") and target.endswith(")"):
        reference = target[1:-1].strip()

        if reference == "variable" and last_var:
            reference = last_var

        value = resolve_reference(reference)

        if value is not None:
            print(value)
        else:
            print(f"[Error: Reference '{reference}' not found]")

        return

    print("[Error: Invalid display syntax]")


def get_input(target):
    global last_input

    target = target.strip()

    if not (target.startswith("*") and target.endswith("*")):
        print("[Error: Invalid input syntax]")
        return

    prompt = target[1:-1].strip()

    if prompt.startswith("(") and prompt.endswith(")"):
        prompt = prompt[1:-1].strip()

    last_input = input(f"{prompt}: ")


# --------------------------------------------------
# 9. BLOCK COLLECTION
# --------------------------------------------------

def collect_operation(lines, start):
    block = []
    index = start + 1

    while index < len(lines):
        current = lines[index].strip()

        if current == "End-operation":
            return block, index + 1

        block.append(current)
        index += 1

    print("[Error: Missing End-operation]")
    return None, len(lines)


def collect_conditional_actions(lines, start):
    actions = []
    index = start

    while index < len(lines):
        current = lines[index].strip()

        if not current:
            index += 1
            continue

        if current.startswith(("(If)", "(if)")):
            break

        if current.startswith("operation:<"):
            operation_block, next_index = collect_operation(
                lines, index
            )

            if operation_block is None:
                return actions, len(lines)

            actions.extend(lines[index:next_index])
            index = next_index
            continue

        actions.append(lines[index])
        index += 1

    return actions, index


# --------------------------------------------------
# 10. OPERATION EXECUTION
# --------------------------------------------------

def run_operation(op_type, block):
    global last_value

    if op_type == "math":
        for line in block:
            line = line.strip()

            if line.startswith("calculation:"):
                expression = line[len("calculation:"):].strip()
                result = calculate_expression(expression)

                if result is not None:
                    last_value = result
                    print(result)

        return

    if op_type == "repeat":
        count = None
        body = []

        for line in block:
            line = line.strip()

            if line.startswith("@intensity-") and line.endswith("-"):
                intensity = line[len("@intensity-"):-1]

                if not re.fullmatch(r"\d+", intensity):
                    print("[Error: Invalid repeat intensity]")
                    return

                count = int(intensity)
            else:
                body.append(line)

        if count is None:
            print("[Error: Repeat intensity is missing]")
            return

        for _ in range(count):
            run_lines(body)

        return

    if op_type == "forever":
        body = []
        intensity_found = False

        for line in block:
            line = line.strip()

            if line == "@intensity-forever-":
                intensity_found = True
            else:
                body.append(line)

        if not intensity_found:
            print("[Error: Forever intensity is missing]")
            return

        while True:
            run_lines(body)

    else:
        print(f"[Error: Unknown operation: {op_type}]")


# --------------------------------------------------
# 11. MAIN INTERPRETER
# --------------------------------------------------

def run_lines(lines):
    global last_var
    global last_input
    global last_recalled
    global last_value

    index = 0

    while index < len(lines):
        line = lines[index].strip()

        # Empty lines and comments.
        if not line or (
            line.startswith("|") and line.endswith("|")
        ):
            index += 1
            continue

        # Display.
        if line.startswith("display.text="):
            target = line[len("display.text="):]
            display_value(target)
            index += 1
            continue

        # Declare variable.
        if line.startswith("store-variable;") and line.endswith(":"):
            name = line[len("store-variable;"):-1].strip()

            if not name:
                print("[Error: Variable identifier is missing]")
            else:
                last_var = name

            index += 1
            continue

        # Store variable value.
        if line.startswith("store-value;") and line.endswith(":"):
            raw_value = line[len("store-value;"):-1].strip()

            if last_var is None:
                print("[Error: Declare a variable first]")
            else:
                variables[last_var] = parse_value(raw_value)
                last_value = variables[last_var]
                save_vault()

            index += 1
            continue

        # Shorthand storage.
        if line.startswith("store:") and line.endswith(";"):
            raw_value = line[len("store:"):-1].strip()
            target = last_var if last_var is not None else "default"

            variables[target] = parse_value(raw_value)
            last_value = variables[target]
            save_vault()

            index += 1
            continue

        # Input.
        if line.startswith("input.text="):
            target = line[len("input.text="):]
            get_input(target)

            index += 1
            continue

        # Store submitted input.
        if line == "store=info-user-gave;":
            target = last_var if last_var is not None else "info-user-gave"

            variables[target] = parse_value(last_input)
            last_value = variables[target]
            save_vault()

            index += 1
            continue

        # Save memory.
        if line.startswith("keep/in/memory#"):
            memory_key = normalize_memory_key(
                line[len("keep/in/memory#"):].strip()
            )

            if not memory_key:
                print("[Error: Memory identifier is missing]")
            else:
                memories[memory_key] = parse_value(last_input)
                save_vault()

            index += 1
            continue

        # Update memory.
        if line.startswith("keep/updated/memory#"):
            memory_key = normalize_memory_key(
                line[len("keep/updated/memory#"):].strip()
            )

            if not memory_key:
                print("[Error: Memory identifier is missing]")
                index += 1
                continue

            if memory_key not in memories:
                print(f"[Error: Memory '{memory_key}' not found]")
                index += 1
                continue

            new_value = parse_value(last_input)

            archive_key = memory_key.replace("id{", "id#{", 1)

            erased_memories[archive_key] = memories[memory_key]
            memories[memory_key] = new_value
            updated_memories[memory_key] = new_value

            save_vault()

            index += 1
            continue

        # Erase memory.
        if line == "erase:":
            if index + 1 >= len(lines):
                print("[Error: Memory identifier is missing]")
                break

            raw_target = lines[index + 1].strip()
            memory_key = normalize_memory_key(raw_target)

            if memory_key in memories:
                erased_memories[raw_target] = memories.pop(memory_key)
                save_vault()
            else:
                print(f"[Error: Memory '{memory_key}' not found]")

            index += 2
            continue

        # Recall memory.
        if line.startswith("apply(memory#") and line.endswith(");"):
            reference = line[len("apply("):-2].strip()
            memory_key = extract_memory_key(reference)

            if memory_key is None or memory_key not in memories:
                print(f"[Error: Memory '{memory_key}' not found]")
            else:
                last_recalled = memories[memory_key]
                last_input = str(last_recalled)
                last_value = last_recalled

            index += 1
            continue

        # Conditional blocks.
        if line.startswith("(If)") or line.startswith("(if)"):
            if index + 2 >= len(lines):
                print("[Error: Incomplete conditional block]")
                break

            condition_line = lines[index + 1].strip()
            then_line = lines[index + 2].strip()

            passed = evaluate_condition(line, condition_line)

            if not then_line.startswith("(then)"):
                print("[Error: Missing (then) statement]")
                index += 3
                continue

            if "match" in line.lower() and not then_line.startswith(
                "(then) match:"
            ):
                print("[Error: Positive match requires '(then) match:']")
                index += 3
                continue

            actions, next_index = collect_conditional_actions(
                lines, index + 3
            )

            if passed:
                run_lines(actions)

            index = next_index
            continue

        # Standalone GT / LT.
        if line.startswith("GT") or line.startswith("LT"):
            print(eval_gt_lt(line))
            index += 1
            continue

        # Operations.
        if line.startswith("operation:<") and line.endswith(">"):
            op_type = line[len("operation:<"):-1].strip()

            block, next_index = collect_operation(lines, index)

            if block is None:
                break

            run_operation(op_type, block)
            index = next_index
            continue

        # End-operation outside an operation.
        if line == "End-operation":
            print("[Error: End-operation without an open operation]")
            index += 1
            continue

        # Unknown syntax.
        print(f"[Error: Unknown MovaScript syntax: {line}]")
        index += 1


# --------------------------------------------------
# 12. INTERPRETER ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    target_file = sys.argv[1] if len(sys.argv) > 1 else CODE_FILE

    load_vault()

    if not os.path.exists(target_file):
        print(f"Create '{target_file}' to run your MovaScript code!")
        sys.exit(1)

    try:
        with open(target_file, "r", encoding="utf-8") as file:
            run_lines(file.read().splitlines())

    except KeyboardInterrupt:
        print("\nMovaScript execution stopped.")
        save_vault()

    except (OSError, UnicodeError) as error:
        print(f"[Interpreter file error: {error}]")
 
