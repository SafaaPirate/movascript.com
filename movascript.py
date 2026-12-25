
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
last_recalled = None


# --------------------------------------------------
# 1. VALUE PARSING
# --------------------------------------------------

def parse_value(raw):
    raw = str(raw).strip()

    if raw.lstrip("-").isdigit():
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


# --------------------------------------------------
# 2. VAULT LOADING
# --------------------------------------------------

def load_vault():
    if not os.path.exists(VAULT_FILE):
        return

    section = None

    with open(VAULT_FILE, "r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()

            if not line:
                continue

            if line == "vault-memory-client:":
                continue

            if line == "variable=":
                section = "var"
                continue

            elif line == "memory=":
                section = "mem"
                continue

            elif line == "erased memory:=":
                section = "erased"
                continue

            elif line == "updated-memory=":
                section = "updated"
                continue

            if "=" not in line:
                continue

            key, value = line.split("=", 1)
            parsed = parse_value(value)

            if section == "var" and key.startswith("variable#"):
                variables[key[len("variable#"):]] = parsed

            elif section == "mem" and key.startswith("memory#"):
                memories[key[len("memory#"):]] = parsed

            elif section == "erased":
                erased_memories[key] = parsed

            elif section == "updated" and key.startswith(
                "keep/updated/memory#"
            ):
                updated_memories[
                    key[len("keep/updated/memory#"):]
                ] = parsed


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
            file.write(
                f"keep/updated/memory#{key}={value}\n"
            )


# --------------------------------------------------
# 4. ID AND REFERENCE RESOLUTION
# --------------------------------------------------

def get_value_by_id(id_str, search_memories=True):

    id_str = str(id_str).strip()

    for key, value in variables.items():
        if f"{{{id_str}}}" in key or key == id_str:
            return value

    if search_memories:
        for key, value in memories.items():
            if f"{{{id_str}}}" in key or key == id_str:
                return value

    return None


def resolve_reference(reference):

    reference = reference.strip().strip('"').strip("'")

    if reference.startswith("variable#"):
        key = reference[len("variable#"):]

        if key in variables:
            return variables[key]

    if reference.startswith("memory#"):
        key = reference[len("memory#"):]

        if key in memories:
            return memories[key]

    if reference in variables:
        return variables[reference]

    if reference in memories:
        return memories[reference]

    id_match = re.search(r"\{(.*?)\}", reference)

    if id_match:
        return get_value_by_id(id_match.group(1))

    return None


def get_memory_reference(reference):

    match = re.search(r"memory#([^\s\";]+)", reference)

    if not match:
        return None

    return match.group(1)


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

    if variables:
        value = numeric_value(list(variables.values())[-1])

        if value is not None:
            return value

    return 0.0


def eval_gt_lt(expr_line):

    is_gt = expr_line.startswith("GT")

    expression = expr_line[2:].strip()

    # Direct number, ID, variable ID, or memory ID.
    if expression.startswith("variable#") or expression.startswith("memory#"):
        target_value = resolve_reference(expression)

    elif expression.startswith("id{"):
        target_value = resolve_reference(expression)

    elif "{" in expression and "}" in expression:
        target_value = resolve_reference(expression)

    else:
        target_value = parse_value(expression)

    target_number = numeric_value(target_value)

    if target_number is None:
        print(f"[Error: Invalid GT/LT target: {expression}]")
        return False

    current_number = get_current_value()

    if is_gt:
        return current_number > target_number

    return current_number < target_number


# --------------------------------------------------
# 6. MATH OPERATIONS
# --------------------------------------------------

def calculate_expression(raw_calc):

    if not raw_calc.startswith("[") or not raw_calc.endswith("]"):
        print("[Error: Invalid calculation syntax]")
        return None

    expression = raw_calc[1:-1].strip()

    if "=" not in expression or "&" not in expression:
        print("[Error: Invalid calculation expression]")
        return None

    operation, rest = expression.split("=", 1)

    operation = operation.strip()

    parts = rest.split("&", 1)

    if len(parts) != 2:
        print("[Error: Two operands are required]")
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

    # Positive memory matching:
    # (If) match:
    # memory#nameid{ID}
    #
    # The documentation's ".." is a placeholder.
    # It must be replaced before execution.

    if "match" in header.lower():

        if condition_line == "..":
            print("[Error: Replace the '..' placeholder with a memory reference]")
            return False

        memory_key = get_memory_reference(condition_line)

        if memory_key is None:
            print("[Error: Memory reference not found in match condition]")
            return False

        memory_value = memories.get(memory_key)

        if memory_value is None:
            print(f"[Error: Memory '{memory_key}' not found]")
            return False

        return str(last_input) == str(memory_value)

    # Negative memory matching:
    # input="not-match-memory#nameid{ID}"

    if "not-match-memory#" in condition_line:

        memory_key = get_memory_reference(condition_line)

        if memory_key is None:
            return False

        memory_value = memories.get(memory_key)

        if memory_value is None:
            return True

        return str(last_input) != str(memory_value)

    # Ordinary memory matching.

    if "memory#" in condition_line:

        memory_key = get_memory_reference(condition_line)

        if memory_key is None:
            return False

        memory_value = memories.get(memory_key)

        if memory_value is None:
            return False

        return str(last_input) == str(memory_value)

    # Variable comparison:
    # "Score"={100}

    if "={" in condition_line:

        variable_name, expected = condition_line.split("={", 1)

        variable_name = variable_name.strip().strip('"')
        expected = expected.rstrip("}").strip()

        actual = None

        if variable_name in variables:
            actual = variables[variable_name]

        else:
            for key, value in variables.items():
                if key.lower().startswith(variable_name.lower()):
                    actual = value
                    break

        if actual is None:
            actual = get_value_by_id(variable_name)

        return str(actual) == str(parse_value(expected))

    # GT / LT comparisons.

    if condition_line.startswith("GT") or condition_line.startswith("LT"):
        return eval_gt_lt(condition_line)

    return False


# --------------------------------------------------
# 8. MAIN INTERPRETER
# --------------------------------------------------

def run_lines(lines):

    global last_var, last_input, last_recalled

    i = 0

    while i < len(lines):

        line = lines[i].strip()

        # ------------------------------------------
        # Empty lines and comments
        # ------------------------------------------

        if not line or (
            line.startswith("|") and line.endswith("|")
        ):
            i += 1
            continue

        # ------------------------------------------
        # Display text
        # ------------------------------------------

        if line.startswith("display.text="):

            target = line[len("display.text="):]

            if target.startswith("*") and target.endswith("*"):
                print(target[1:-1])

            elif target.startswith("("):

                clean = target.strip("()")

                value = resolve_reference(clean)

                if value is not None:
                    print(value)

                else:
                    print(f"[Error: {clean} not found]")

            i += 1

        # ------------------------------------------
        # Variable declaration
        # ------------------------------------------

        elif line.startswith("store-variable;") and line.endswith(":"):

            last_var = line[len("store-variable;"):-1].strip()

            i += 1

        # ------------------------------------------
        # Store variable value
        # ------------------------------------------

        elif line.startswith("store-value;") and line.endswith(":"):

            raw_value = line[len("store-value;"):-1]

            if last_var:
                variables[last_var] = parse_value(raw_value)
                save_vault()

            else:
                print("[Error: Declare a variable first]")

            i += 1

        # ------------------------------------------
        # Shorthand storage
        # ------------------------------------------

        elif (
            line.startswith("store:") and line.endswith(";")
        ) or (
            line.startswith("store;") and line.endswith(":")
        ):

            raw_value = line[6:-1]

            target_key = last_var if last_var else "default"

            variables[target_key] = parse_value(raw_value)

            save_vault()

            i += 1

        # ------------------------------------------
        # User input
        # ------------------------------------------

        elif line.startswith("input.text="):

            target = line[len("input.text="):]

            if target.startswith("*") and target.endswith("*"):

                prompt = target[1:-1].strip()

                if prompt.startswith("(") and prompt.endswith(")"):
                    prompt = prompt[1:-1]

                last_input = input(f"{prompt}: ")

            else:
                print("[Error: Invalid input syntax]")

            i += 1

        # ------------------------------------------
        # Capture submitted input
        # ------------------------------------------

        elif line == "store=info-user-gave;":

            target_key = last_var if last_var else "info-user-gave"

            variables[target_key] = parse_value(last_input)

            save_vault()

            i += 1

        # ------------------------------------------
        # Save memory
        # ------------------------------------------

        elif line.startswith("keep/in/memory#"):

            memory_key = line.split("#", 1)[1].strip()

            memories[memory_key] = parse_value(last_input)

            save_vault()

            i += 1

        # ------------------------------------------
        # Update memory
        # ------------------------------------------

        elif line.startswith("keep/updated/memory#"):

            memory_key = line.split("#", 1)[1].strip()

            new_value = parse_value(last_input)

            if memory_key in memories:

                archive_key = memory_key.replace(
                    "id{", "id#{", 1
                )

                erased_memories[archive_key] = memories[memory_key]

            memories[memory_key] = new_value

            updated_memories[memory_key] = new_value

            save_vault()

            i += 1

        # ------------------------------------------
        # Erase memory
        # ------------------------------------------

        elif line == "erase:":

            if i + 1 < len(lines):

                raw_target = lines[i + 1].strip()

                clean_key = raw_target.replace("#", "", 1)

                if clean_key in memories:

                    erased_memories[raw_target] = memories.pop(clean_key)

                    save_vault()

                else:
                    print(f"[Error: Memory '{clean_key}' not found]")

            i += 2

        # ------------------------------------------
        # Recall memory
        # ------------------------------------------

        elif line.startswith("apply(memory#") and line.endswith(");"):

            memory_key = line[len("apply(memory#"):-2].strip()

            if memory_key in memories:

                last_recalled = memories[memory_key]

                last_input = str(last_recalled)

            else:
                print(f"[Error: Memory '{memory_key}' not found]")

            i += 1

        # ------------------------------------------
        # Conditional blocks
        # ------------------------------------------

        elif line.startswith("(If)") or line.startswith("(if)"):

            if i + 2 >= len(lines):
                print("[Error: Incomplete conditional block]")
                break

            condition_line = lines[i + 1].strip()
            then_line = lines[i + 2].strip()

            passed = evaluate_condition(line, condition_line)

            # Collect action lines following the then marker.

            action_lines = []

            j = i + 3

            while j < len(lines):

                next_line = lines[j].strip()

                if not next_line:
                    break

                if next_line.startswith(
                    ("(If)", "(if)", "operation:<", "End-operation")
                ):
                    break

                action_lines.append(next_line)

                j += 1

            if passed and (
                then_line.startswith("(then)")
            ):
                run_lines(action_lines)

            i = j

        # ------------------------------------------
        # Standalone GT / LT
        # ------------------------------------------

        elif line.startswith("GT") or line.startswith("LT"):

            print(eval_gt_lt(line))

            i += 1

        # ------------------------------------------
        # Operations
        # ------------------------------------------

        elif line.startswith("operation:<"):

            op_type = line[len("operation:<"):-1].strip()

            block = []

            i += 1

            while i < len(lines) and lines[i].strip() != "End-operation":

                block.append(lines[i].strip())

                i += 1

            if i >= len(lines):
                print("[Error: Missing End-operation]")
                break

            # --------------------------------------
            # Math operation
            # --------------------------------------

            if op_type == "math":

                for block_line in block:

                    if block_line.startswith("calculation:"):

                        raw_calc = block_line[len("calculation:"):].strip()

                        result = calculate_expression(raw_calc)

                        if result is not None:

                            variables["math_result"] = result

                            save_vault()

                            print(result)

            # --------------------------------------
            # Repeat operation
            # --------------------------------------

            elif op_type == "repeat":

                count = 1
                body = []

                for block_line in block:

                    if (
                        block_line.startswith("@intensity-")
                        and block_line.endswith("-")
                    ):

                        intensity = block_line[len("@intensity-"):-1]

                        try:
                            count = int(intensity)

                        except ValueError:
                            print("[Error: Invalid repeat intensity]")
                            count = 0

                    else:
                        body.append(block_line)

                for _ in range(count):
                    run_lines(body)

            # --------------------------------------
            # Forever operation
            # --------------------------------------

            elif op_type == "forever":

                body = [
                    block_line
                    for block_line in block
                    if block_line != "@intensity-forever-"
                ]

                while True:
                    run_lines(body)

            else:
                print(f"[Error: Unknown operation: {op_type}]")

            # Move past End-operation.

            i += 1

        # ------------------------------------------
        # Unknown syntax
        # ------------------------------------------

        else:

            print(f"[Error: Unknown MovaScript syntax: {line}]")

            i += 1


# --------------------------------------------------
# 9. INTERPRETER ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":

    target_file = sys.argv[1] if len(sys.argv) > 1 else CODE_FILE

    load_vault()

    if os.path.exists(target_file):

        try:

            with open(target_file, "r", encoding="utf-8") as file:

                run_lines(file.read().splitlines())

        except KeyboardInterrupt:

            print("\nMovaScript execution stopped.")

            save_vault()

    else:

        print(f"Create '{target_file}' to run your MovaScript code!")
