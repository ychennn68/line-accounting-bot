class StateManager:
    def __init__(self):
        # 紀錄使用者的餘額
        # 格式: { "user_id": 1000 }
        self.balances = {}
        
        # 紀錄使用者目前正在進行的記帳輸入
        # 格式: { "user_id": { "type": "支出", "item": "晚餐", "amount": 100 } }
        self.sessions = {}

    def get_balance(self, user_id):
        return self.balances.get(user_id, 0)

    def add_transaction(self, user_id, type_str, amount):
        if user_id not in self.balances:
            self.balances[user_id] = 0
            
        if type_str in ["收入", "收"]:
            self.balances[user_id] += amount
        elif type_str in ["支出", "支"]:
            self.balances[user_id] -= amount

        return self.balances[user_id]

    def get_session(self, user_id):
        return self.sessions.get(user_id)

    def set_session(self, user_id, session_data):
        self.sessions[user_id] = session_data

    def clear_session(self, user_id):
        if user_id in self.sessions:
            del self.sessions[user_id]

state_manager = StateManager()
