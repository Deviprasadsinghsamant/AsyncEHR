// The server turns extra assistant requests away unread, so asking again is safe.
export async function whenFree(send, wanted = () => true, pause = 4000) {
  for (let left = 8; ; left--) {
    try {
      return await send();
    } catch (e) {
      if (!e.busy || !left) throw e;
      await new Promise((resume) => setTimeout(resume, pause));
      if (!wanted()) throw e;
    }
  }
}
