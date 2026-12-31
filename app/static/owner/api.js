let loggedIn = false;
export const setLoggedIn = value => {
  loggedIn = value;
};

export async function api(path, method = 'GET', body) {
  const options = {method};
  if (body) {
    options.headers = {'Content-Type': 'application/json'};
    options.body = JSON.stringify(body);
  }
  const response = await fetch('/api' + path, options);
  const answer = await response.json().catch(() => ({}));
  if (response.ok) return answer;
  if (response.status === 401 && loggedIn) location.reload();
  throw Error(typeof answer.detail === 'string' ? answer.detail : 'Please check what you typed.');
}
