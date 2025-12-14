document.addEventListener('DOMContentLoaded', () => {
	const selectFileButton = document.getElementById('selectFileBtn');
	const fileInput = document.getElementById('videoInput');
	const selectedFileContainer = document.getElementById('selectedFileName');
	const form = document.getElementById('uploadForm');
	const sendResultCard = document.getElementById('sendResultCard');
	const sendResult = document.getElementById('sendResult');

	const renderSelectedFiles = (files) => {
		if (!selectedFileContainer) {
			return;
		}
		selectedFileContainer.innerHTML = '';
		if (!files.length) {
			selectedFileContainer.textContent = '';
			return;
		}
		const list = document.createElement('ul');
		files.forEach((file) => {
			const item = document.createElement('li');
			item.textContent = file.name;
			list.appendChild(item);
		});
		selectedFileContainer.appendChild(list);
	};

	const showResult = (message, isError = false) => {
		if (!sendResult || !sendResultCard) {
			return;
		}
		sendResultCard.hidden = false;
		sendResult.textContent = message;
		sendResult.classList.toggle('text-red-600', isError);
		sendResult.classList.toggle('text-green-600', !isError);
		sendResultCard.classList.toggle('border-red-200', isError);
		sendResultCard.classList.toggle('bg-red-50', isError);
		sendResultCard.classList.toggle('border-green-200', !isError);
		sendResultCard.classList.toggle('bg-green-50', !isError);
	};

	selectFileButton?.addEventListener('click', (event) => {
		event.preventDefault();
		fileInput?.click();
	});

	fileInput?.addEventListener('change', () => {
		renderSelectedFiles(Array.from(fileInput.files || []));
	});

	form?.addEventListener('submit', async (event) => {
		event.preventDefault();
		if (!fileInput || !fileInput.files.length) {
			showResult('先に動画ファイルを選択してください。', true);
			return;
		}

		const endpoint = form.getAttribute('action') || '/api/upload_files/';
		const formData = new FormData(form);
		showResult('アップロード中...', false);
		try {
			const response = await fetch(endpoint, {
				method: 'POST',
				body: formData,
			});
			const contentType = response.headers.get('content-type') || '';
			let payload;
			if (contentType.includes('application/json')) {
				payload = await response.json();
			} else {
				payload = await response.text();
			}
			if (!response.ok) {
				const errorMessage = typeof payload === 'string' ? payload : payload?.message;
				throw new Error(errorMessage || 'アップロードに失敗しました。');
			}
			const successMessage = typeof payload === 'string' ? payload : payload?.message;
			showResult(successMessage || 'アップロードが完了しました。');
			form.reset();
			if (fileInput) {
				fileInput.value = '';
			}
			renderSelectedFiles([]);
		} catch (error) {
			showResult(error.message || '通信中に問題が発生しました。', true);
		}
	});

	renderSelectedFiles([]);
});
