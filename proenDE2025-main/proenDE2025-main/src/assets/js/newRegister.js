document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("form");
    const loginIdInput = document.getElementById("login_id");
    const passwordInput = document.getElementById("password");
    const rePasswordInput = document.getElementById("re-password");

    const validateEmail = (email) => {
        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        return emailRegex.test(email);
    };

    const validateForm = () => {
        const loginId = loginIdInput.value.trim();
        const password = passwordInput.value;
        const rePassword = rePasswordInput.value;

        if (!validateEmail(loginId)) {
            alert("ログインIDは有効なメールアドレスである必要があります。");
            return false;
        }

        if (password !== rePassword) {
            alert("パスワードが一致しません。");
            return false;
        }

        return true;
    };

    const sendData = async (formData) => {
        try {
            const response = await fetch("/api/users/new", {
                method: "POST",
                body: formData,
            });

            if (response.ok) {
                alert("登録が成功しました。");
                // window.location.href = "/success"; // Redirect to a success page if needed
            } else {
                const errorData = await response.json();
                alert(`登録に失敗しました: ${errorData.message || "不明なエラー"}`);
            }
        } catch (error) {
            alert(`エラーが発生しました: ${error.message}`);
        }
    };

    form.addEventListener("submit", (event) => {
        event.preventDefault();

        if (validateForm()) {
            const formData = new FormData(form);
            sendData(formData);
        }
    });
});