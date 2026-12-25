# movascript.com
This language purpose is to create, keep, update, erase memories and archive erased memories without needing complex Databases or APIs. You can keep variables, archive variables, add variables, do mathematical operations with variables too. You can also apply and use memories wherever you want. To learn more about it, visit and have a look.

# MovaScript (`.mova`)

**MovaScript** is a lightweight, Turing-complete programming language designed with a built-in persistent memory vault (`mova.vault`)—allowing developers to store, recall, update, and archive variables and user memories without complex databases or APIs.
We will explore some features. 
---

## Quick Start

1. Download `movascript.py`, `index.mova`, and `mova.vault` into the same folder.
2. Write your MovaScript code inside `index.mova`.
3. Run your program from the terminal:
   ```bash
   python movascript.py index.mova
   

---

## Official Syntax Guide and suitable Examples 

### 1. Comments
Wrap any note in vertical bars | ... | so the interpreter ignores it:
text

|This is a comment in MovaScript|


### 2. Displaying Output
* **Print plain text:**
  
  display.text=*Hello, World!*
  
* **Print a stored variable:**
  
  display.text=(score)#scoreid{s1}
  

### 3. Variables & Two-Step Assignment

store-variable;score#scoreid{s1}:
store-value;100:


### 4. User Input & Memory Lifecycle
* **Prompt user:**
  
  input.text=*(enter password)*
  store=info-user-gave;
  
* **Save to persistent memory:**
  
  keep/in/memory#userpassid{p1}

* **Recall memory:**
  
  apply(memory#userpassid{p1});
  ```
* **Update memory (automatically archives old value):**
  
  keep/updated/memory#userpassid{p1}

  note:When using this, kindly open mova.vault file, save updated memories there. To know how to do that, scroll down to Persistent Storage column. 
  
* **Erase memory:**
  
  erase:
  userpassid#{p1}
  ```

### 5. Conditionals (`(If)` / `(then)`) & Comparisons
* **Match / Not-Match Memory:**
  
  (If) match:
  input="memory#userpassid{p1}"
  (then) match:
  display.text=*Access Granted!*
  
* **Greater Than (`GT`) & Less Than (`LT`):**
  
  (If):
  GT10
  (then)
  display.text=*Score is greater than 10*
  

### 6. Operations (`operation:<...>`)
* **Math (`add=`, `sub=`, `mul=`, `div=`):**
  
  operation:<math>
  calculation:[add=score#id{s1} & bonus#id{s2}]
  End-operation
  
* **Repeat Loop:**
  
  operation:<repeat>
  @intensity-5-
  display.text=*MovaScript!*
  End-operation
  
* **Infinite Loop:**
  
  operation:<forever>
  display.text=*Running...*
  End-operation
  

---

## Persistent Storage (`mova.vault`)
All variables, active memories, erased records, and update histories are automatically saved in `mova.vault`:

vault-memory-client:
variable=
variable#scoreid{s1}=100
memory=
memory#userpassid{p1}
erased memory:=
updated-memory=

We'll explore little more workflows in the main manual if you don't understand this! 
